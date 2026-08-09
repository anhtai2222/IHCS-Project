# MODULE_REFERENCE.md — Tài liệu chi tiết toàn hệ thống IHCS

> **Mục đích**: một file duy nhất đủ để hiểu toàn bộ dự án — từng module làm gì,
> nhận vào gì, sinh ra gì, nối với nhau ra sao, và những con số/bẫy thực tế đã đo được.
> Đây là tài liệu mô tả **trạng thái thực của repo**, không phải bản thiết kế mong muốn.
>
> _Cập nhật: 2026-08-09. Nguồn số liệu: `Phase_1_PC_Training/reports/`, `models/`,
> artifact `ihcs_raspi_policy_0.1.0` (build 2026-08-08T07:00:55Z)._

---

## Mục lục

1. [Hệ thống là gì](#1-hệ-thống-là-gì)
2. [Sự thật về phần cứng — đọc trước khi đọc code](#2-sự-thật-về-phần-cứng--đọc-trước-khi-đọc-code)
3. [Sơ đồ luồng dữ liệu tổng thể](#3-sơ-đồ-luồng-dữ-liệu-tổng-thể)
4. [Từ điển dữ liệu](#4-từ-điển-dữ-liệu)
5. [Phase 1 — Pipeline huấn luyện trên PC](#5-phase-1--pipeline-huấn-luyện-trên-pc)
6. [Artifact — giao diện giữa hai pha](#6-artifact--giao-diện-giữa-hai-pha)
7. [Phase 2 — Runtime advisory trên Raspberry Pi](#7-phase-2--runtime-advisory-trên-raspberry-pi)
8. [Lớp an toàn](#8-lớp-an-toàn)
9. [Triển khai: Docker và Yocto](#9-triển-khai-docker-và-yocto)
10. [Kết quả đo hiện tại](#10-kết-quả-đo-hiện-tại)
11. [Cách chạy lại toàn bộ](#11-cách-chạy-lại-toàn-bộ)
12. [Giới hạn đã biết và việc còn lại](#12-giới-hạn-đã-biết-và-việc-còn-lại)
13. [Bản đồ tài liệu khác](#13-bản-đồ-tài-liệu-khác)

---

## 1. Hệ thống là gì

IHCS (Intelligent Hierarchical Control System) là hệ **giám sát + khuyến nghị** cho
một băng tải kéo bằng động cơ DC, gồm hai pha tách rời hoàn toàn qua một gói artifact:

| | Phase 1 | Phase 2 |
|---|---|---|
| Chạy ở đâu | Laptop/PC (CPU hoặc GPU) | Raspberry Pi 4 |
| Làm gì | Nạp dữ liệu đo → huấn luyện LSTM + nhận dạng mô hình plant → đóng gói artifact | Nạp artifact → suy luận mỗi chu kỳ → sinh advisory JSON |
| Ngôn ngữ | Python 3.12, PyTorch | Python 3, ONNX Runtime + osqp |
| Đầu ra | `ihcs_raspi_policy_<ver>.tar.gz` | JSON khuyến nghị cho người vận hành |

Hai thành phần thông minh, **khác nhau về bản chất**:

| | LSTM Anomaly | Linear MPC |
|---|---|---|
| Loại | Mô hình học máy (học từ dữ liệu) | Thuật toán tối ưu (không học) |
| Tri thức đến từ | 16.8k mẫu vận hành thực | Mô hình trạng thái tuyến tính nhận dạng từ cùng dữ liệu đó |
| Trả lời câu hỏi | "Hệ có đang chạy bất thường không?" | "Nên đặt lệnh bao nhiêu để bám mục tiêu mà không vượt giới hạn?" |
| Đầu ra | `anomaly_score` (số thực ≥ 0) | `u*` (điện áp lệnh), quy đổi ra `recommended_delta_setpoint_rpm` |
| Vai trò trong vòng | Giám sát → đưa vào lớp an toàn | Đề xuất → đưa cho người duyệt |
| Giải thích được | Hạn chế (mạng neural) | Đầy đủ (nghiệm của một QP với Q, R, N tường minh) |

**Không có Reinforcement Learning.** PPO đã bị loại khỏi kiến trúc ngày 2026-05-17,
code lưu ở `archive/ppo_legacy/`. Lý do trong `DECISION_LOG.md [2026-05-17]`:
giải thích được khi bảo vệ, xử lý ràng buộc cứng, không có khoảng cách sim-to-real,
không cần GPU khi triển khai.

---

## 2. Sự thật về phần cứng — đọc trước khi đọc code

Đây là phần dễ hiểu nhầm nhất của dự án. Các sự thật dưới đây đã được **đo** từ
file thu thập thật, ghi trong `docs/technical/REAL_DATASET_FEATURE_SPEC.md`:

| Sự thật | Bằng chứng | Hệ quả |
|---|---|---|
| **Rig chạy vòng hở, không có PID** | `corr(voltage, speed) = 0.994`; điện áp giữ nguyên trong mỗi mức lệnh, không dao động để giữ tốc độ | MPC đề xuất **lệnh drive (điện áp/duty)**, không phải setpoint cho PID |
| **Là động cơ DC, không phải servo** | Không có vòng phản hồi vị trí/tốc độ nào trong dữ liệu | Tên `ihcs_servo_conveyor` trong code là **legacy naming** |
| **Tốc độ lấy mẫu 1 Hz** | `dt = 1.0 s` trong `horizon_config.json` và plant model | Cửa sổ LSTM 50 mẫu = 50 giây thực; horizon MPC 20 bước = 20 giây |
| **Chuỗi lệnh: thanh ghi → driver → điện áp** | `cmd_register` bão hòa ở ≈24.8 V (ray nguồn) | `u_max = 24.8 V` trong `constraints.json` |
| **`setpoint_rpm` là giá trị hiệu chuẩn, không phải lệnh thật** | Thang đo thanh ghi **đổi giữa các lần thu thập** | Hiệu chuẩn phải đo lại cho từng bộ file |
| **Dòng điện thô là nhiễu ở 1 Hz** | `acf(1) = 0.205`, p50 = 0.0264 A | Dùng `current_lp15_a` (trung bình trượt 15 s) làm biến trạng thái |

> ⚠️ **Mâu thuẫn tài liệu đang tồn tại (chưa sửa)**
> `shared/safety/safety_invariants.md` Invariant 6 và `shared/contracts/mpc_contract.md`
> vẫn ghi *"PID remains the low-level controller"*, `manifest.json` vẫn ghi
> `control_role = "mpc_recommends_pid_setpoint"`, và `docs/technical/ARCHITECTURE.md`
> vẫn mô tả kiến trúc PPO cũ. Phần cứng thực không có PID.
> Câu hỏi mở này được ghi tại `REAL_DATASET_FEATURE_SPEC.md §Q2`.
> Khi trình bày, hãy dùng mô tả trong file này, không dùng ARCHITECTURE.md.

---

## 3. Sơ đồ luồng dữ liệu tổng thể

```mermaid
flowchart TB
    subgraph P1["PHASE 1 — PC (offline)"]
        CSV["CSV thu thập thật<br/>ai_training_data6/7.csv"]
        PROF["profile_raw_source.py<br/>kiểm định dữ liệu"]
        ING["ingest_bench_csv.py<br/>→ historian long format"]
        DB[("SQLite historian<br/>ihcs.sqlite")]
        DER["derive_signals.py<br/>tín hiệu dẫn xuất"]
        WIDE["export_timeseries_csv.py<br/>→ timeseries_wide.csv"]
        DS["build_lstm_dataset.py<br/>cửa sổ trượt + scaler"]
        TRAIN["train_lstm_anomaly.py<br/>→ model.onnx + thresholds"]
        ID["identify_plant.py<br/>→ plant_model_ss.npz (A,B,C,D)"]
        EVALF["inject_eval_faults.py<br/>+ evaluate_anomaly_detector.py"]
        PKG["package_for_raspi.py<br/>→ artifact + checksums"]

        CSV --> PROF --> ING --> DB --> DER --> WIDE --> DS
        DS --> TRAIN --> EVALF
        WIDE --> ID
        TRAIN --> PKG
        ID --> PKG
    end

    ART["ARTIFACT<br/>ihcs_raspi_policy_0.1.0.tar.gz"]
    PKG --> ART

    subgraph P2["PHASE 2 — Raspberry Pi (online)"]
        LOAD["artifact_loader.py<br/>verify SHA-256, fail closed"]
        OBS["observation dict<br/>1 mẫu/chu kỳ"]
        LSTM["LSTM anomaly (ONNX)<br/>→ anomaly_score"]
        MPC["mpc_controller.py<br/>giải QP bằng osqp → u*"]
        ENV["safety_envelope.py<br/>clip / block"]
        JSON["advisory JSON"]
        HMI["cli_hmi.py<br/>người vận hành duyệt"]

        LOAD --> OBS
        OBS --> LSTM --> ENV
        OBS --> MPC --> ENV
        ENV --> JSON --> HMI
    end

    ART --> LOAD
    HMI -.->|"chỉnh tay thanh ghi lệnh<br/>KHÔNG có đường ghi tự động"| CSV
```

Điểm cốt lõi của kiến trúc: **vòng lặp chỉ khép kín qua con người**. Không tồn tại
đường code nào đi từ mô hình xuống thẳng phần cứng — điều này được kiểm chứng bằng
script tĩnh `verify_no_plc_writes.py`.

---

## 4. Từ điển dữ liệu

### 4.1 Kênh đo gốc (đọc từ CSV thô)

| Kênh | Đơn vị | Ghi chú |
|---|---|---|
| `speed_rpm` | RPM | Kênh dự đoán được nhất, acf(1) = 0.9986 |
| `voltage_v` | V | Điện áp đặt lên động cơ, bão hòa ở ≈24.8 V |
| `current_a` | A | Nhiễu ở 1 Hz (acf(1) = 0.205), p50 = 0.0264 A |
| `cmd_register` | — | Thanh ghi lệnh của PLC; hiệu chuẩn → `setpoint_rpm` |

### 4.2 Mười đặc trưng vào LSTM

Danh sách chuẩn nằm ở `Phase_1_PC_Training/data/processed/feature_list.json` và được
sao vào artifact tại `preprocessing/feature_list.json`:

| # | Đặc trưng | Nguồn | Ý nghĩa |
|---|---|---|---|
| 1 | `setpoint_rpm` | hiệu chuẩn từ `cmd_register` | Điểm làm việc danh định của mức lệnh |
| 2 | `speed_rpm` | đo | Tốc độ thực |
| 3 | `voltage_v` | đo | Tác động thực tế lên động cơ |
| 4 | `current_a` | đo | Giữ lại để bắt quá độ nhanh của lỗi |
| 5 | `current_lp15_a` | dẫn xuất | Trung bình trượt **trailing** 15 s — thành phần mang tải |
| 6 | `tracking_error_rpm` | dẫn xuất | Lệch so với điểm làm việc của mức lệnh (không phải sai số vòng kín) |
| 7 | `accel_rpm_s` | dẫn xuất | Đạo hàm tốc độ |
| 8 | `power_w` | dẫn xuất | `voltage_v × current_a` |
| 9 | `speed_per_volt_rpm_v` | dẫn xuất | Độ lợi tức thời, chặn khi `voltage_v > 1` |
| 10 | `current_ripple_a` | dẫn xuất | Độ gợn dòng, cửa sổ trailing |

**Quy tắc nhân quả (bắt buộc)**: mọi đặc trưng dẫn xuất phải tính được từ các mẫu
tại thời điểm ≤ t, vì Phase 2 dựng đầu vào từng mẫu một. Mọi cửa sổ trượt đều là
**trailing**, không được dùng cửa sổ căn giữa.

**Năm đặc trưng đã bị loại** (2026-08-04, vì thoái hóa trên dữ liệu thật):
`temp_c` (không có cảm biến), `load_torque_est_nm` (corr 0.9886 với `current_a`),
`mech_power_w`, `efficiency_est` (đạt 1.296 tức hiệu suất >100%),
`tracking_error_integral_rpm_s` (trôi vô hạn).

---

## 5. Phase 1 — Pipeline huấn luyện trên PC

### 5.0 File cấu hình (`Phase_1_PC_Training/configs/`)

| File | Điều khiển cái gì |
|---|---|
| `project.yaml` | Metadata dự án, version |
| `signal_registry.yaml` | **Nguồn chân lý** về mọi tín hiệu chuẩn: tên, đơn vị, dải hợp lệ, công thức dẫn xuất |
| `raw_source_mapping.yaml` | Danh sách file CSV nguồn + ánh xạ cột + hiệu chuẩn thanh ghi |
| `plc_tag_mapping.yaml` | Ánh xạ tag PLC → tên chuẩn (đường nạp PLC dạng long) |
| `system_parameters.yaml` | Hằng số động cơ/drive, giới hạn an toàn |
| `dataset.yaml` | Resample, chia tập, cửa sổ trượt, danh sách 10 đặc trưng |
| `lstm_anomaly.yaml` | Kiến trúc + siêu tham số huấn luyện + phân vị ngưỡng |
| `export_raspi.yaml` | Nội dung và version của artifact |

### 5.1 `db/create_historian.py` (311 dòng)

Tạo SQLite historian rỗng theo schema chuẩn.

- **Vào**: `signal_registry.yaml`, `system_parameters.yaml`
- **Ra**: `data/historian/ihcs.sqlite`
- **API**: `create_historian()`, `get_signal_id()`
- **Schema**: dạng **long** — bảng tín hiệu (định nghĩa), bảng mẫu đo
  (`run_id`, `timestamp`, `signal_id`, `value`, `quality`), bảng run.
- Chạy lại phải xóa file cũ; script không tự migrate.

### 5.2 `preprocessing/profile_raw_source.py` (516 dòng)

**Cổng kiểm định**: một file CSV chỉ được phép trở thành dữ liệu huấn luyện sau khi
qua bước này. Đây là module đã ngăn dự án huấn luyện trên một file nhiễu trắng.

- **Vào**: CSV thô
- **Ra**: `reports/raw_feature_profile_*.json|md`
- **Kiểm tra**: tự tương quan từng kênh theo lag, dải giá trị, tỉ lệ bị kẹp,
  tương quan chéo giữa các kênh, khoảng trống thời gian, ngưỡng dung sai nhiễu trắng
  (`white_noise_tolerance()`).
- **Bài học lịch sử**: `ai_training_data4.csv` có acf(1) = 0.9986 → dùng được;
  file trước đó |r| ≤ 0.0176 ở mọi lag → là nhiễu trắng, không có động học để học.

### 5.3 `preprocessing/ingest_bench_csv.py` (681 dòng)

Nạp file thu thập thật (5 cột, không header) vào historian.

- **Vào**: các file trong `raw_source_mapping.yaml: source.files`
- **Ra**: bản ghi long trong `ihcs.sqlite`, một `run_id` cho mỗi file + báo cáo JSON
- **API**: `ingest_bench_sources()`, `resample_uniform()`, `despike_register()`, `build_setpoint()`
- **Việc nó làm**:
  - Phân tích cột thời gian ở hai định dạng (`mm:ss` trôi và ISO tuyệt đối)
  - Resample về lưới đều 1 Hz
  - Khử gai thanh ghi lệnh
  - **Hiệu chuẩn `cmd_register` → `setpoint_rpm`** bằng bảng tra đo được từ chính file
- **Bẫy**: bảng tra **kẹp** ngoài khoảng thanh ghi 2780–3200 mà không báo lỗi. Một
  file tương lai ra lệnh 3500 sẽ đọc thành 964 RPM. Đã có test khóa hành vi này.

### 5.4 `preprocessing/ingest_raw_plc_csv.py` (211 dòng)

Đường nạp thay thế cho CSV PLC dạng long chuẩn (hợp đồng
`shared/contracts/raw_plc_csv_contract.md`). Xác thực tag, đơn vị, dải trước khi ghi.
Hiện chưa dùng trong luồng chính vì rig cấp file dạng bench.

### 5.5 `preprocessing/derive_signals.py` (396 dòng)

Tính các tín hiệu dẫn xuất **ngay trong historian**, theo công thức khai báo ở
`signal_registry.yaml` — không hard-code trong Python.

- **Vào/Ra**: cùng một `ihcs.sqlite`
- Sinh: `tracking_error_rpm`, `accel_rpm_s`, `power_w`, `current_lp15_a`,
  `current_ripple_a`, `speed_per_volt_rpm_v`, …
- Mọi cửa sổ đều trailing để giữ tính nhân quả.

### 5.6 `preprocessing/export_timeseries_csv.py` (83 dòng)

Xoay historian từ dạng long sang **wide** (mỗi tín hiệu một cột) →
`data/processed/timeseries_wide.csv`. Đây là đầu vào chung cho cả huấn luyện LSTM
và nhận dạng plant, đảm bảo hai mô hình nhìn cùng một chuỗi số.

### 5.7 `datasets/splitting.py` (211 dòng)

Module dùng chung cho cả builder và các evaluator — nơi định nghĩa "thế nào là một
tập chia hợp lệ".

- **API**: `segment_ids()`, `temporal_split_codes()`, `blocked_split_codes()`,
  `purge_run_starts()`, `split_runs()`, `windows_from_runs()`, `summarise()`
- **`segment_ids`**: cắt chuỗi tại mọi khoảng trống > `max_segment_gap_s` (5 s).
  Cửa sổ không bao giờ được bắc qua một khoảng trống.
- **`blocked_split_codes`**: chia theo khối luân phiên thay vì cắt đuôi thời gian.
- **`purge_run_starts`**: bỏ 50 mẫu đầu mỗi run để không cửa sổ nào chạm ranh giới chia tập.
- **Bẫy**: `segment_ids` không được rút gọn thành ép kiểu int64 — pandas 2 giữ đơn vị
  cột (`datetime64[us]`), một phép `/1e9` cứng đã từng nhân sai mọi khoảng trống lên
  1000 lần (lỗi E11).

### 5.8 `datasets/build_lstm_dataset.py` (290 dòng)

Biến CSV wide thành tập dữ liệu cửa sổ trượt sẵn sàng huấn luyện.

- **Vào**: `timeseries_wide.csv` + `dataset.yaml`
- **Ra**: `train_windows.npz`, `val_windows.npz`, `test_windows.npz`,
  `scaler.json`, `feature_list.json`, `split_index.npz`, `dataset_frame.csv`
- **Tham số hiện tại**: resample 1000 ms, `max_fill_gap_ms` 5000,
  chia 70/15/15 chiến lược `blocked` (100 khối, chu kỳ 20), purge 50,
  cửa sổ **50 mẫu**, stride 1, chuẩn hóa `standard` (fit trên tập train)
- **Vì sao `blocked`**: cả hai file thu thập đều quét thanh ghi lệnh **tăng đơn điệu**
  2780 → 3200 và không bao giờ giảm. Cắt đuôi thời gian sẽ huấn luyện ở 115–600 RPM
  và kiểm thử ở 830–993 RPM — điểm số khi đó đo khả năng ngoại suy, không phải khả
  năng phát hiện.
- **Bẫy**: `dataset_frame.csv` mới là khung mà `split_index.npz` đánh số theo, không
  phải `timeseries_wide.csv` (bước resample của builder thêm 85 hàng). Các evaluator
  nay **raise** khi độ dài lệch, thay vì âm thầm fallback — đúng chỗ từng che giấu lỗi E12.

### 5.9 `training/lstm_model.py` (52 dòng)

Kiến trúc dùng chung.

```python
LSTMModel(input_size=10, hidden_size=128, num_layers=2, output_size=10, dropout=0.3)
forward(x)           # (B, 49, 10) → (B, 10)   lấy bước cuối, dự đoán bước kế
forward_sequence(x)  # trả về toàn chuỗi (không dùng ở nhánh anomaly hiện tại)
export_to_onnx(...)  # opset 17, batch động
```

### 5.10 `training/train_lstm_anomaly.py` (250 dòng)

**Đây là chỗ dễ mô tả sai nhất — hãy đọc kỹ.**

Mô hình **không** phải autoencoder tái tạo cả cửa sổ. Nó là **dự đoán một bước tới**:

```
Cửa sổ 50 bước  →  đầu vào  = 49 bước đầu   (B, 49, 10)
                →  mục tiêu = bước thứ 50   (B, 10)
                →  loss     = MSE(dự đoán, thực tế)
anomaly_score   =  MSE trên 10 đặc trưng của bước đó
```

- **Vào**: `train_windows.npz`, `val_windows.npz`, `lstm_anomaly.yaml`
- **Ra**: `models/lstm_anomaly/model.onnx`, `thresholds.json`, `metrics.json`,
  `window_config.json` (`window_size = 49`, `n_features = 10` — độ rộng ONNX thật)
- **Huấn luyện**: Adam lr 1e-3, weight decay 1e-4, batch 256, tối đa 200 epoch,
  early stopping patience 20, `ReduceLROnPlateau`, clip grad norm 1.0, AMP khi có GPU,
  khôi phục trọng số tốt nhất.
- **Ngưỡng**: phân vị **95** (warning) và **99** (critical) của MSE từng mẫu trên tập
  validation. Không phải hằng số tự đặt — ngưỡng đi theo phân bố của chính mô hình.
- **Không giám sát**: không dùng nhãn lỗi ở bất kỳ đâu trong huấn luyện.
- Thời gian: ~8 phút trên CPU 12 nhân.

### 5.11 `training/train_all_gpu.py` (108 dòng)

Trình điều phối huấn luyện trên máy GPU (AWS). Chạy tuần tự các mô hình đang hoạt động.
Chỉ còn LSTM anomaly kể từ khi PPO bị loại.

### 5.12 `identification/identify_plant.py` (783 dòng)

Nhận dạng hệ thống — thay thế hoàn toàn vai trò "huấn luyện" cho nhánh điều khiển.

- **Vào**: `timeseries_wide.csv` (hoặc dữ liệu kích thích)
- **Ra**: `models/plant_model_ss.npz` chứa `A, B, C, D, dt, x_eq, u_eq` + tên trạng thái
- **API**: `collect_data_from_csv()`, `fit_state_space()`, `validate_model()`, `identify_plant()`
- **Mô hình**: rời rạc, dạng lệch (deviation form) quanh điểm làm việc

  ```
  x = [speed_rpm, current_lp15_a]      u = [voltage_v]      dt = 1.0 s
  x⁺ − x_eq = A(x − x_eq) + B(u − u_eq)
  ```

- **Chia tập `blocked` (10 khối)**, không phải theo thời gian: kích thích trên rig này
  bị vón cụm; chia theo thời gian để lại đuôi validation là một đoạn giữ lệnh không đổi
  (std tốc độ 10.4 RPM so với 249.5 khi huấn luyện), nơi R² chỉ đo khả năng dự đoán nhiễu.
- **Cổng nghiệm thu**: R²_val của `speed_rpm` ≥ 0.95 (đạt **0.9999**),
  của `current_lp15_a` ≥ 0.70 (đạt **0.9806**).
- **Ghi chú quan trọng**: tên trạng thái được lưu trong `.npz` và được `MPCController`
  kiểm tra lại khi nạp — mô hình đảo thứ tự trạng thái sẽ báo lỗi rõ ràng thay vì
  sai trục âm thầm.

### 5.13 `identification/prbs_input.py` (93 dòng)

Sinh tín hiệu kích thích PRBS (nhị phân và nhiều mức) để lần thu thập tới có đủ
kích thích hai chiều. **Chưa được dùng trên rig thật** — đây chính là việc còn thiếu
số 1 (xem §12).

### 5.14 `evaluation/inject_eval_faults.py` (385 dòng)

Phủ các episode lỗi tổng hợp lên **tập test thật đã giữ riêng**, chỉ để chấm điểm.

- Loại lỗi: `belt_overload`, `brush_wear`, `mechanical_jam`, `sensor_dropout`, `supply_sag`
- Episode được co giãn để chiếm ~15% số hàng test
- **Dữ liệu huấn luyện không chứa lỗi tổng hợp nào** — quyết định Q1 ngày 2026-08-04
- Mọi báo cáo sinh ra đều đóng dấu `validation_type: synthetic_overlay_on_real_baseline`

### 5.15 `evaluation/evaluate_anomaly_detector.py` (507 dòng)

Chấm điểm **file ONNX đã export** (không phải checkpoint PyTorch) trên nhãn ở trên.

- **Ra**: `reports/anomaly_evaluation.json|md`
- Báo cáo: precision / recall / F1 / FPR ở cả hai ngưỡng, tỉ lệ MSE lỗi/bình thường,
  số episode bắt được theo từng loại lỗi, sai số tái tạo theo từng đặc trưng
- **Hai lỗi lịch sử đã sửa ở module này** (2026-08-05), đáng nhớ khi bảo vệ:
  1. Evaluator từng chấm **nhầm dữ liệu** — đọc `test_windows.npz` dựng từ chuỗi sạch
     trong khi nhãn đến từ bản đã tiêm lỗi.
  2. Nhãn cửa sổ từng **lệch với cái mô hình dự đoán** — gán nhãn bất thường nếu *bất kỳ*
     mẫu nào trong cửa sổ bất thường, trong khi mô hình chỉ dự đoán bước cuối.
     1 502 mẫu lỗi phình thành 2 204 cửa sổ dương (54% tập test).
  Sau khi sửa, tỉ lệ MSE lỗi/bình thường nhảy từ 1.25× lên 52.4×.

### 5.16 `export/package_for_raspi.py` (374 dòng)

Đóng gói artifact.

- **Vào**: `export_raspi.yaml`, các file trong `models/`, `data/processed/`
- **Ra**: thư mục `artifacts/ihcs_raspi_policy_<ver>/` + `releases/<ver>.tar.gz`
- Sinh `manifest.json`, `model_card.md`, `checksums.sha256` (SHA-256 mọi file)
- Báo `missing_files` nếu thiếu thành phần bắt buộc — không đóng gói im lặng

### 5.17 `db_rag/` — lớp tri thức tùy chọn

| File | Vai trò |
|---|---|
| `generate_chunks.py` (330) | Sinh chunk văn bản từ historian: thẻ tín hiệu, tóm tắt run, episode sự kiện, tóm tắt dataset/artifact |
| `build_index.py` (116) | Dựng chỉ mục vector FAISS cục bộ từ `chunks.jsonl` |
| `retrieval.py` (138) | `RAGRetriever` — truy hồi ngữ cảnh |

**Ràng buộc tuyệt đối**: RAG chỉ dùng cho tìm kiếm / giải thích / audit.
Không bao giờ là dữ liệu huấn luyện số, không được sửa bất kỳ trường an toàn nào
(Invariant 7–9).

### 5.18 `simulation/` — đã ngừng dùng

| File | Trạng thái |
|---|---|
| `servo_conveyor_sim.py` | Mô phỏng bậc nhất, viết cho môi trường huấn luyện PPO — **deprecated** |
| `pid_controller.py` | PID rời rạc, chỉ tồn tại trong mô phỏng cũ — **không nằm trong hệ thống thật** |

Đây là nguồn gốc của hiểu nhầm "hệ có PID". Không có.

### 5.19 `pipelines/run_pipeline.py` (363 dòng)

Trình chạy end-to-end. Mỗi bước trả về một dict tóm tắt; lỗi được **thu thập chứ không
nuốt im lặng**.

| # | Bước | Module | Cờ bỏ qua |
|---|---|---|---|
| 0a | `profile` | `profile_raw_source` | `--profile` để bật |
| 0b | `ingest_bench` | `ingest_bench_csv` | `--skip-ingest-bench` |
| 1 | `ingest` | `ingest_raw_plc_csv` | `--skip-ingest` |
| 2 | `derive` | `derive_signals` | `--skip-derive` |
| 3 | `export_csv` | `export_timeseries_csv` | `--skip-export-csv` |
| 4 | `dataset` | `build_lstm_dataset` | `--skip-dataset` |
| 5 | `lstm_anomaly` | `train_lstm_anomaly` | `--skip-lstm-anomaly` |
| 6 | `identify` | `identify_plant` | `--skip-identify` |
| 7a | `inject_eval_faults` | `inject_eval_faults` | `--skip-evaluate` |
| 7b | `evaluate` | `evaluate_anomaly_detector` | `--skip-evaluate` |
| 8 | `package` | `package_for_raspi` | `--skip-package` |

Bước 3 hỏng sẽ tự bỏ qua các bước 4–8 phụ thuộc.

### 5.20 `scripts/` — CLI mỏng

`ingest.py` (nạp → dẫn xuất → xuất CSV), `train.py` (huấn luyện mô hình đang hoạt động),
`export.py` (đóng gói artifact). Đều là wrapper gọi module tương ứng.

---

## 6. Artifact — giao diện giữa hai pha

Hợp đồng: `shared/contracts/artifact_contract.md`.

```
ihcs_raspi_policy_0.1.0/
├── manifest.json          # metadata + cờ an toàn
├── model_card.md
├── checksums.sha256       # SHA-256 mọi file
├── preprocessing/
│   ├── scaler.json                # mean/std fit trên tập train
│   ├── feature_list.json          # 10 đặc trưng, ĐÚNG THỨ TỰ
│   ├── observation_config.json    # window_size 50, stride 1, scaler standard
│   ├── signal_registry.json
│   └── system_parameters.json
├── lstm_anomaly/
│   ├── model.onnx                 # đầu vào (B, 49, 10) → (B, 10)
│   ├── thresholds.json            # warning 0.9915 (p95), critical 1.4042 (p99)
│   ├── metrics.json
│   └── window_config.json
└── mpc/
    ├── plant_model.npz            # A, B, C, D, dt, x_eq, u_eq, state_names
    ├── cost_weights.json          # Q, R, rho_I
    ├── constraints.json           # u_min/u_max, du_min/du_max, I_max
    ├── horizon_config.json        # N = 20, dt = 1.0
    └── safety_envelope.json       # giới hạn RPM hướng người vận hành
```

**Năm file mô hình được triển khai là MỘT BỘ.** `scaler.json` khớp với `model.onnx`
khớp với `thresholds.json`. Trộn từ hai lần huấn luyện sẽ cho điểm bất thường vô nghĩa
mà không có lỗi nào được ném ra — runtime kiểm tra được số lượng đặc trưng nhưng
**không** phát hiện được scaler cũ có cùng độ rộng.

---

## 7. Phase 2 — Runtime advisory trên Raspberry Pi

### 7.1 `runtime/artifact_loader.py` (124 dòng)

- **API**: `ArtifactLoader`, `ArtifactIntegrityError`
- Xác minh SHA-256 từng file theo `checksums.sha256`, kiểm tra `manifest.json` có đủ
  các trường an toàn.
- **Fail closed (Invariant 10)**: checksum sai hoặc thiếu → từ chối khởi động,
  **không sinh advisory nào**.

### 7.2 `runtime/mpc_controller.py` (552 dòng) — trái tim nhánh điều khiển

**Bài toán được giải mỗi chu kỳ:**

```
min  Σ (y_k − r)ᵀ Q (y_k − r) + Δu_kᵀ R Δu_k + ρ_I ε_I,k²
s.t. x_{k+1} = A x_k + B u_k                (động học, dạng lệch)
     u_min ≤ u_k ≤ u_max                    (ràng buộc CỨNG)
     Δu_min ≤ Δu_k ≤ Δu_max                 (ràng buộc CỨNG, tốc độ đổi lệnh)
     I_k ≤ I_max + ε_I,  ε_I ≥ 0            (ràng buộc MỀM, có slack)
```

**Giá trị thực đang dùng** (`Phase_1_PC_Training/models/`):

| Tham số | Giá trị | Cơ sở |
|---|---|---|
| `N` | 20 bước | 20 s ở dt = 1 s ≈ 5 hằng số thời gian tốc độ (τ = 4.12 s) |
| `dt` | 1.0 s | Phải khớp `plant_model.npz`, nếu lệch → raise khi nạp |
| `Q` | `[[1.0]]` | Chi phí bám tốc độ, đơn vị RPM² |
| `R` | `[[771.2]]` | **Đã đổi thang từ 0.5** khi biến điều khiển đổi từ RPM sang V: `R_V = 0.5 × 39.2742² = 771.2` giữ nguyên độ mượt vật lý |
| `ρ_I` | 1e3 | Phạt vi phạm dòng mềm |
| `u` | 0 – 24.8 V | Ray nguồn đo được, nơi thanh ghi lệnh bão hòa |
| `Δu` | ±1.273 V/tick | Tương đương 50 RPM/tick ở 39.2742 RPM/V |
| `I_max` | 0.1 A (mềm) | Trên p99 quan sát (0.0544 A), dưới giới hạn cứng 0.15 A |

**Cách hiện thực để đạt < 10 ms trên Pi 4**: ma trận thưa của QP được dựng **một lần**
lúc khởi động và giữ nguyên suốt vòng đời controller; mỗi tick chỉ làm mới các vector
vế phải `q`, `l`, `u`. osqp được warm-start giữa các lần gọi liên tiếp.

**Invariant 15 được cưỡng chế tại đây**: mọi trạng thái solver khác `solved` được
chuyển thành một `block_reason` và trả về cho caller. Không bao giờ đề xuất nghiệm cũ
hoặc nghiệm dở dang. Bản đồ trạng thái: `primal infeasible` → `mpc_primal_infeasible`,
`dual infeasible` → `mpc_dual_infeasible`, v.v.

> ⚠️ `ρ_I = 1e3` hiện **quá yếu** để controller chịu đánh đổi bám tốc độ nhằm tránh
> giới hạn dòng, vì hàm chi phí trộn RPM² với A². Nó báo cáo vi phạm chính xác, nhưng
> bảo vệ thật nằm ở ràng buộc cứng `u_max` và `safety_envelope.py`. Ghi tại OPEN_QUESTIONS #35.

### 7.3 `runtime/safety_envelope.py` (97 dòng)

Lớp phòng thủ chiều sâu, áp **sau** khi MPC đã giải (Invariant 13).

- Kẹp `delta_setpoint_rpm` vào ±50 RPM
- Kẹp `recommended_setpoint_rpm` vào [0, 1000] RPM
- Chặn hẳn khi `anomaly_score` vượt ngưỡng
- **Đây là nơi `anomaly_score` gặp khuyến nghị của MPC** — LSTM không đi vào hàm mục
  tiêu của MPC, nó đi vào cổng an toàn. Hai nhánh chỉ hợp lưu ở đây.

### 7.4 `runtime/inference_engine.py` (458 dòng) — điều phối một chu kỳ

Trình tự mỗi tick:

1. Dựng vector đặc trưng từ `observation` dict (một mẫu), theo `feature_list.json`
   trong artifact — engine đọc danh sách từ artifact và tự thích ứng, không hard-code.
2. Chuẩn hóa bằng `scaler.json`, đẩy vào hàng đợi cửa sổ (`deque`).
3. Chạy ONNX → `anomaly_score` = MSE giữa dự đoán và mẫu đo thực tế.
4. Dựng `x0` theo đúng `state_names` của plant model.
5. Gọi `MPCController.compute(x0, r, u_prev)`.
6. **Nếu bị chặn** → khuyến nghị `null`, `confidence = 0.0`, kèm `block_reason`.
7. **Nếu giải được** → quy đổi `u_next` (VOLT) sang RPM bằng `rpm_per_volt = 39.2742`,
   rồi mới đưa qua safety envelope.
8. Sinh advisory JSON với đầy đủ trường an toàn.

> 🔧 **Lỗi đã sửa 2026-08-05, đáng nhớ**: trước đó `u_next` được gán thẳng vào
> `recommended_setpoint_rpm` — tức là báo cáo một giá trị **điện áp** như thể nó là
> **tốc độ**. Ở điểm làm việc của rig, 22 V được công bố thành "660 RPM", và safety
> envelope đi kẹp một con số chưa từng mang đơn vị RPM.

Cấu trúc advisory JSON (hợp đồng `shared/contracts/advisory_contract.md`):

```json
{
  "timestamp_utc": "...",
  "mode": "advisory_only",
  "system_id": "ihcs_servo_conveyor",
  "current_state": { "setpoint_rpm": ..., "speed_rpm": ..., "current_lp15_a": ..., "voltage_v": ... },
  "recommendation": {
    "type": "command_setpoint_recommendation",
    "recommended_delta_setpoint_rpm": -50,
    "recommended_setpoint_rpm": 1450,
    "confidence": 0.87
  },
  "model_evidence": {
    "lstm_anomaly_score": 0.21,
    "mpc_controller_version": "...",
    "mpc_solver_status": "solved"
  },
  "safety": {
    "human_approval_required": true,
    "autonomous_action": false,
    "plc_write_allowed": false,
    "plc_write_performed": false
  },
  "operator_action_required": true
}
```

### 7.5 `safety/safety_checks.py` (70 dòng)

`verify_advisory()` / `is_safe()` — kiểm tra độc lập rằng một advisory JSON thỏa mãn
mọi bất biến trước khi nó được hiển thị. Ném `SafetyViolationError` nếu không.

### 7.6 `hmi/cli_hmi.py` (124 dòng)

Giao diện dòng lệnh cho người vận hành: hiển thị advisory đã định dạng, hỏi duyệt/từ chối,
ghi quyết định vào `logs/operator_decisions.jsonl`. Cờ `--auto-reject` cho chạy tự động
không tương tác. **Đây là điểm duy nhất vòng lặp khép lại — bằng tay.**

### 7.7 `rag/rag_context.py` (80 dòng)

`RagContextProvider` — nạp chỉ mục từ artifact nếu có, trả về ngữ cảnh giải thích kèm
advisory. Thiếu chỉ mục thì **suy giảm êm** (Invariant 11), không làm hỏng chu kỳ.

### 7.8 `scripts/`

| Script | Việc |
|---|---|
| `verify_artifact.py` | Kiểm tra toàn vẹn artifact trước khi nạp lên Pi |
| `run_advisory_smoke.py` | Chạy **một** chu kỳ suy luận với observation tổng hợp, kiểm tra toàn bộ bất biến, in advisory. `Usage: run_advisory_smoke.py <artifact_dir>` |
| `verify_no_plc_writes.py` | Quét tĩnh toàn bộ runtime tìm `write_register`, `write_coil`, … — phải trả về **0 vi phạm** |

---

## 8. Lớp an toàn

`shared/safety/safety_invariants.md` định nghĩa **15 bất biến**. Tóm tắt:

| # | Bất biến | Cưỡng chế ở đâu |
|---|---|---|
| 1–3 | Chỉ advisory, bắt buộc người duyệt, không tự động tác động | `inference_engine.py`, `safety_checks.py` |
| 4 | Không tồn tại code ghi PLC trong v1 | `verify_no_plc_writes.py` (kiểm tra tĩnh) |
| 5 | Không gian hành động chỉ gồm `recommended_(delta_)setpoint_rpm` | `safety_envelope.py` |
| 6 | *"PID là bộ điều khiển cấp thấp"* | ⚠️ **mâu thuẫn phần cứng thật** — xem §2 |
| 7–9 | RAG không được sửa trường an toàn, không duyệt lệnh, không ghi PLC | `rag_context.py` |
| 10 | Checksum sai → fail closed | `artifact_loader.py` |
| 11 | Thiếu chỉ mục RAG → suy giảm êm | `rag_context.py` |
| 12 | Đầu vào kém chất lượng → chặn hoặc suy giảm an toàn | `inference_engine.py` |
| 13 | Safety envelope áp **sau** suy luận | `safety_envelope.py` |
| 14 | Trường an toàn phải tường minh trong JSON | `advisory_contract.md` |
| 15 | MPC vô nghiệm → fail safe, chặn khuyến nghị | `mpc_controller.py` |

Lệnh kiểm chứng nhanh:

```bash
python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes
python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact \
    Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0
python Phase_2_RaspberryPi_Deployment/scripts/run_advisory_smoke.py \
    Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0
```

---

## 9. Triển khai: Docker và Yocto

### 9.1 Docker (`docker/`)

| File | Vai trò |
|---|---|
| `Dockerfile.phase1` | Ảnh huấn luyện (PyTorch, pandas, …) |
| `Dockerfile.phase2` | Ảnh runtime (ONNX Runtime, osqp) |
| `compose.yaml` | Hai service `phase1`, `phase2`; `phase2` phụ thuộc `phase1` |
| `requirements/{phase1,phase2,dev,rag,rl}.txt` | Tách phụ thuộc theo vai trò; `rl.txt` chỉ còn phục vụ code lưu trữ |

### 9.2 Yocto (`Phase_2_RaspberryPi_Deployment/yocto/`)

Ảnh Linux nhúng cho Raspberry Pi 4:

```
yocto/
├── build-setup.sh
├── kas/ihcs-rpi4.yml                 # cấu hình kas cho RPi4
├── conf/{local,bblayers}.conf.sample
└── meta-ihcs/
    ├── conf/layer.conf
    ├── recipes-core/images/ihcs-image.bb
    └── recipes-ihcs/
        ├── osqp/python3-osqp_1.1.1.bb       # solver QP, không có sẵn trong Poky
        └── ihcs-runtime/ihcs-runtime_0.1.0.bb + files/ihcs-advisory.service
```

### 9.3 Tích hợp `plc-app` (kho ngoài)

Ứng dụng HMI thực tế nằm ở `/home/tai/yocto/meta-localcustom` (ngoài repo này).
Tình trạng tích hợp ghi tại `PROJECT_STATE.md [2026-08-05]`:

- `services/ai_service.py` chạy ONNX, tính đủ 10 đặc trưng theo cửa sổ trailing,
  ánh xạ MSE → thang 0..1 qua ngưỡng đã huấn luyện để `settings.json` (0.7/0.9)
  giữ nguyên ý nghĩa, và nêu tên kênh gây lỗi trong cảnh báo.
- `models/` chứa `anomaly.onnx`, `scaler.json`, `thresholds.json`,
  `window_config.json`, `command_calibration.json`.
- Đã sửa lỗi chặn boot: `main.py` import `MainWindow` trong khi `ui/main_window.py`
  định nghĩa `HMIWindow` — ứng dụng trước đó **chưa từng khởi động được**.
- `settings.json: ai.command_register` vẫn là `null`, khiến recall tụt (~0.59 so với
  ~0.77 ở chế độ đầy đủ). Việc còn treo.

---

## 10. Kết quả đo hiện tại

_Nguồn: `reports/plant_id_report.md` và `reports/anomaly_evaluation.md`, sinh 2026-08-08._

### 10.1 Dữ liệu

| Chỉ số | Giá trị |
|---|---|
| File nguồn | `ai_training_data6.csv`, `ai_training_data7.csv` |
| Số hàng sau resample 1 Hz | 16 854 |
| Điểm làm việc (`voltage_v` trung bình) | 12.66 V |
| Chuyển bậc thanh ghi | 832 — **toàn bộ là tăng, không có lần nào giảm** |

### 10.2 Nhận dạng plant

| Trạng thái | Cổng R²_val | Đạt được | Kết quả |
|---|---|---|---|
| `speed_rpm` | ≥ 0.95 | **0.9999** | PASS |
| `current_lp15_a` | ≥ 0.70 | **0.9806** | PASS |

Cặp chuyển tiếp dùng: 16 836 / 16 853 (17 cặp bị bỏ do khoảng trống lấy mẫu).
Chia khối: train/val = 13 472 / 3 364.

### 10.3 Phát hiện bất thường

Tập test: 1 844 cửa sổ, 325 chồng lấn lỗi tiêm (**17.62%**), 14 episode.

| Ngưỡng | Giá trị | Precision | Recall | F1 | FPR | Episode bắt được |
|---|---|---|---|---|---|---|
| warning (p95) | 0.9915 | 0.688 | 0.720 | 0.704 | 0.070 | 13/14 (93%) |
| critical (p99) | 1.4042 | 0.798 | 0.646 | 0.714 | 0.035 | 12/14 (86%) |

Tỉ lệ MSE lỗi / bình thường: **61.7×**. Tỉ lệ gần 1.0 nghĩa là mô hình tái tạo lỗi
dễ như trạng thái bình thường, tức không có năng lực phát hiện bất kể đặt ngưỡng ở đâu.

Theo loại lỗi (ngưỡng warning): `belt_overload` 4/4, `brush_wear` 2/2,
`mechanical_jam` 2/3, `sensor_dropout` 3/3, `supply_sag` 2/2.

> ⚠️ Mọi con số phát hiện đều là `synthetic_overlay_on_real_baseline`. Nền là dữ liệu
> vận hành thật, nhưng **các lỗi là tổng hợp**. Không được trình bày như hiệu năng
> trên lỗi thật. Ngoài ra không so precision giữa các lần chạy mà không kèm base rate
> (`reports/eval_fault_injection.json: anomalous_fraction_of_test`).

### 10.4 Kiểm thử

| Bộ | Số test | Trạng thái |
|---|---|---|
| `Phase_1_PC_Training/tests` | 116 | xanh |
| `Phase_2_RaspberryPi_Deployment/tests` | 52 | xanh |
| `archive/ppo_legacy/.../tests` | 9 | code lưu trữ, không thuộc hệ thống hiện tại |

Test Phase 2 đáng chú ý: `test_mpc_controller.py`, `test_mpc_feasibility.py`
(kiểm chứng đường fail-safe của Invariant 15), `test_safety_and_hmi.py`,
`test_advisory_runtime.py`.

---

## 11. Cách chạy lại toàn bộ

Từ thư mục `mainpro/`:

```bash
# 0. Môi trường
python -m venv .venv && source .venv/bin/activate
pip install -r docker/requirements/phase1.txt

# 1. Tạo lại historian
rm -f Phase_1_PC_Training/data/historian/ihcs.sqlite
python -m Phase_1_PC_Training.db.create_historian \
    --db Phase_1_PC_Training/data/historian/ihcs.sqlite \
    --signal-registry Phase_1_PC_Training/configs/signal_registry.yaml \
    --system-parameters Phase_1_PC_Training/configs/system_parameters.yaml

# 2. Chạy toàn bộ pipeline (đọc danh sách file từ raw_source_mapping.yaml)
python -m Phase_1_PC_Training.pipelines.run_pipeline --run-id <run_id> --profile
#    profile → ingest → derive → export → dataset → train → identify → inject → evaluate → package
#    LSTM ~8 phút trên CPU 12 nhân

# 3. Kiểm chứng an toàn + artifact
python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes
python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact \
    Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0
python Phase_2_RaspberryPi_Deployment/scripts/run_advisory_smoke.py \
    Phase_1_PC_Training/artifacts/ihcs_raspi_policy_0.1.0

# 4. Test
python -m pytest Phase_1_PC_Training/tests Phase_2_RaspberryPi_Deployment/tests
```

Chạy trong Docker:

```bash
docker compose -f docker/compose.yaml build phase1
docker compose -f docker/compose.yaml run --rm phase1 \
    python -m pytest Phase_1_PC_Training/tests
```

---

## 12. Giới hạn đã biết và việc còn lại

Xếp theo mức độ ảnh hưởng tới độ tin cậy của kết quả:

| # | Giới hạn | Vì sao quan trọng | Hướng xử lý |
|---|---|---|---|
| 1 | **Plant chưa từng được quan sát khi giảm tốc** — 832 chuyển bậc đều tăng | `A`, `B` chỉ khớp quá độ tăng tốc; **không được trình bày như động học đã kiểm chứng** | Thu thập chạy hai chiều hoặc PRBS (`prbs_input.py` đã sẵn sàng), rồi nhận dạng lại — OPEN_QUESTIONS #40 |
| 2 | **Chỉ số phát hiện dựa trên lỗi tổng hợp** | Không phản ánh hiệu năng trên lỗi thật | Gán nhãn tay các sự kiện thật, hoặc chỉ báo cáo phân bố sai số |
| 3 | **Thang thanh ghi lệnh đổi giữa các lần thu thập, chưa rõ lý do** | `setpoint_rpm` và `tracking_error_rpm` — hai đặc trưng của mô hình — được dựng từ hiệu chuẩn này | Đối chiếu với tham số drive — OPEN_QUESTIONS #39 |
| 4 | **Bảng tra hiệu chuẩn kẹp im lặng ngoài dải 2780–3200** | File tương lai lệnh 3500 sẽ đọc thành 964 RPM | Đã có test khóa; phải đo lại trước khi mở dải |
| 5 | **`ρ_I` quá yếu để ràng buộc dòng thực sự có tác dụng kinh tế** | Bảo vệ hiện dựa hoàn toàn vào `u_max` cứng và safety envelope | Chuẩn hóa đơn vị hàm chi phí — OPEN_QUESTIONS #35 |
| 6 | **Tài liệu còn nói tới PID/PPO** | Sai lệch với phần cứng và code thật | Cập nhật `ARCHITECTURE.md`, Invariant 6, `mpc_contract.md`, `manifest.control_role` |
| 7 | **`settings.json: ai.command_register` vẫn `null`** trong `plc-app` | Recall giảm ~0.59 so với ~0.77 | Cấu hình thanh ghi trên thiết bị |
| 8 | **`current_a` thô gần như không dự đoán được** (MSE 1.0087 trên dữ liệu z-score) | Đúng như acf(1) = 0.205 dự báo; tín hiệu nằm ở kênh đã lọc | Đã xử lý bằng `current_lp15_a`; giữ kênh thô chỉ để bắt quá độ |

---

## 13. Bản đồ tài liệu khác

| File | Nội dung |
|---|---|
| `CLAUDE.md` | Quy tắc bắt buộc cho agent làm việc trên repo |
| `PRD.md` | Yêu cầu sản phẩm |
| `TODO.md` | Danh sách task, append-only |
| `docs/technical/REAL_DATASET_FEATURE_SPEC.md` | **Đặc tả quyền uy** về dữ liệu thật và 10 đặc trưng |
| `docs/technical/SAFETY.md`, `SAFETY_VERIFICATION.md` | Phân tích và kiểm chứng an toàn |
| `docs/technical/DATA_FLOW.md` | Luồng dữ liệu chi tiết |
| `docs/technical/DEPLOYMENT.md` | Hướng dẫn triển khai |
| `docs/technical/ARCHITECTURE.md` | ⚠️ **đã cũ** — còn mô tả PPO + PID |
| `docs/workflow/PROJECT_STATE.md` | Trạng thái theo mốc thời gian, append-only |
| `docs/workflow/DECISION_LOG.md` | Mọi quyết định thiết kế kèm lý do và phương án đã bác bỏ |
| `docs/workflow/ERROR_LOG.md` | Lỗi đã gặp (E1…E12) và cách sửa |
| `docs/workflow/OPEN_QUESTIONS.md` | Câu hỏi treo, đánh số (#35, #39, #40, #41…) |
| `docs/workflow/AGENT_HANDOFF.md` | Bàn giao phiên làm việc, kèm mục "Traps" |
| `docs/workflow/RISK_REGISTER.md`, `SAFETY_AUDIT_LOG.md`, `DATASET_ISSUES.md`, `MODEL_EXPERIMENT_LOG.md`, `ARTIFACT_RELEASE_LOG.md` | Nhật ký chuyên đề |
| `shared/contracts/` | `raw_plc_csv_contract.md`, `artifact_contract.md`, `advisory_contract.md`, `mpc_contract.md` |
| `shared/safety/` | `advisory_only.md`, `safety_invariants.md` |

---

## Phụ lục — Ba điểm hay bị nói sai

1. **LSTM ở đây không phải autoencoder.** Nó nhận 49 bước và **dự đoán bước thứ 50**;
   `anomaly_score` là MSE của một bước, không phải sai số tái tạo cả cửa sổ.
   `window_config.json` ghi `window_size = 49` chính vì lý do đó, trong khi
   `observation_config.json` ghi `50` — một cái là độ rộng đầu vào ONNX, một cái là
   độ dài cửa sổ dữ liệu.
2. **MPC điều khiển ĐIỆN ÁP.** `u = voltage_v`. Con số RPM trong advisory chỉ là bản
   quy đổi để người đọc hiểu, thực hiện ở `inference_engine.py` với hệ số 39.2742 RPM/V.
3. **Không có PID, không có servo, không có RL.** Rig là động cơ DC chạy vòng hở;
   PID chỉ tồn tại trong mô phỏng đã deprecated; PPO nằm trong `archive/`.
