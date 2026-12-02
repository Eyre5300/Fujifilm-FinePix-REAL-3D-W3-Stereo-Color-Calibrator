# W3 左右眼校色工具 0.1.2

Fujifilm FinePix REAL 3D W3 stereo colour calibration — match the right camera to the left and generate a colour-only firmware.

[下载 Windows 便携版](https://github.com/Eyre5300/W3StereoCalibrator/releases/latest) · [更新记录](CHANGELOG.md) · [源码许可](LICENSE.txt)

Windows 本地工具：从同一台 Fujifilm FinePix REAL 3D W3 的原始 MPO 色卡照片测量左右差异，生成以官方 1.21 为底包的专用纯颜色固件。当前是**离线验证候选工具**，不是富士官方软件。

**已内置经过哈希核验的官方 1.21 底包，无需另外下载或手动选择。** 默认样片来自官方固件，不用填写机身名称或勾选来源。输出目录自动用第一张样片命名。

## 使用

1. 解压整个 Windows 便携包，运行 `W3StereoCalibrator.exe`。不要只复制 exe。
2. 添加由该机身**官方原版固件**拍摄的 MPO。可导入多张不同光源样片；同一项目不能混入其他机身。旧改版固件拍的照片不能直接用于重新拟合。
3. 默认“**仅对齐左右眼**”：保持左眼，以左眼为目标匹配右眼的颜色和亮度。
4. 如果使用已知色温的补光灯，可选择对应光源。程序用左眼灰阶块估计共同白平衡，先将左眼灰阶校正为中性，再让右眼匹配校正后的左眼。Kelvin 是拍摄光源标签；JPEG 已经过相机白平衡，不能仅凭输入 Kelvin 值恢复传感器色温。同一张照片选择不同 Kelvin 标签不会凭空改变测量结果。此选项不是创意冷暖滑杆，也不承诺认证的绝对色准。
5. 看一眼自动采样框，正确即可点击底部“分析并预览”，无需逐张勾选。定位错误时在“调整色卡”重选四点或编辑坐标：色块 **1、6、19、24 的中心**，不是色卡外角。
6. 每个色块的左半为左眼、右半为右眼，上排校正前、下排校正后预测。24 色直接并排比较；可切换样片，“完整照片”和“验证详情”保留进一步检查。未参与拟合的色块标有 *。验证不通过时不能生成固件。
7. 点击“生成固件”。程序自动核验内置底包并执行原生 ARM 检查，默认保存到“文档/W3校色输出”，固件版本默认 1.22。需要时在“设置”修改输出位置和版本。程序不会操作存储卡或执行刷机。

主按钮固定在窗口底部，色块区域可滚动。Windows 界面使用 Per-Monitor V2 DPI 感知，文字由系统原生绘制，避免整窗低分辨率放大。预览色块采用真实测量值，不额外增强显示颜色。

支持常见 6×4、底行为白到黑灰阶的 24 色卡，需整张可见。导入的是相机直接保存的 MPO，不要用截图、单眼 JPG、经过软件白平衡或重新保存的文件。需要至少 12 个有效彩色色块和 3 个有效灰阶。反光、剪切、太暗、运动模糊或错误定位可能使验证失败。

## 固件范围

- 内置官方 W3 1.21 文件的 SHA256 为 `5cdaa70342e5a16fbcf5c0838dcf0ca98020210470ad343412908c0ec333a4a4`，大小 23,725,128 字节；每次生成时自动核验。程序只从自身资源目录读取，不会误用存储卡或当前文件夹中的同名固件。
- 输出为每台机身独立的固定校正表。普通 **3D 单拍**生效；2D、视频、连续拍摄不在此版本校正范围。
- 不添加 RAW、诊断字段或菜单。选择共同白平衡时左右两眼均校正；默认模式左眼像素保持不变。
- 固件不会根据未来场景的光源色温自动切换。单个光源的校准不能证明所有光源都正确，多张样片必须来自同一机身。未知或已经被其他固件修正的样片不能靠 EXIF 自动识别。
- 版本可选 1.22–1.39，默认 1.22，需与当前机身显示版本不同。程序校验底包，不检测相机当前版本。
- 结果包括 `FPUPDATE.DAT`、`calibration.json`、查找表、完整照片预览、高清拼接色块图 `color-comparison-N.png` 和 SHA256。将程序分享给其他人，让对方在自己的机身上建立新项目，不要将你的机身参数当作通用校正。

## 方法与验证边界

自动读取两眼 JPEG、ISO、快门、光圈、焦距、闪光灯和白平衡信息；每眼独立透视定位。采样后在线性 RGB 中拟合正则化 3×3 矩阵，再用平滑残差场处理矩阵不能解释的变化。参数由逐色块留出检查选择。灰阶、剪切及样片重复均检查。

右眼使用 16³ 三维表；可选共同白平衡的左眼使用 8³ 平滑表。固件执行相同的 Q3 四面体插值和空间舍入。预测从已压缩 JPEG 解码，按原 JPEG 量化表重新编码，对比同质量基线，并检查不同采样区和未拟合外环。采用逐色块保护阈值和亮度检查，不会用总体改善掩盖明显局部退步。

生成时在实际构建字节上执行原生加载器、31 种语言资源切换、两眼 JPEG 交接、所有 LUT 格点与六种四面体顺序、重复处理及越界保护检查。本程序开发验证另包含完整 3648×2432 两眼像素对照。硬件 NAND/ECC、ISP/JPEG、缓存一致性和 RTOS 调度仍是模拟边界，离线通过不等于实机验收。相对色差显示为归一化线性 RGB 距离，不是 CIE ΔE。

## 从源码运行

Python 3.12（含 tkinter），Windows x64：

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

构建便携包：

```powershell
.venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --onedir --name W3StereoCalibrator --collect-all unicorn --add-data "w3cal/assets:w3cal/assets" --manifest windows.manifest main.py
.venv\Scripts\python prepare_windows_exe.py dist\W3StereoCalibrator\W3StereoCalibrator.exe
```

Windows 打包注意：Unicorn 2.1.4 与启用 CFG 的 PyInstaller 启动器存在已记录的兼容性问题（[Unicorn #2281](https://github.com/unicorn-engine/unicorn/issues/2281)、[PyInstaller 官方说明](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#windows-executables-and-control-flow-guard-cfg)）。本项目的第二条构建命令仅清除生成的应用 EXE 的 CFG opt-in 标记并更新 PE 校验和，保留 DEP、ASLR 和其他标记；不修改系统安全设置或任何相机固件。发布包经过此处理。也可按上游说明将启动器源码以 `--no-cfg` 重新编译。不要跳过此兼容性步骤。

自动测试：`python -m unittest discover -s tests -v`。包含 100%、125%、150%、200% 的大小窗口布局及色块左右顺序回归。源码包同样附带底包；启用完整固件集成测试时，将环境变量 `W3_OFFICIAL_FIRMWARE` 设为 `w3cal/assets/FPUPDATE.DAT`。私人样片不随包附带。应用无联网服务、无遥测、无自动更新。命令行的 `--firmware` 为可选项，省略即使用内置底包。项目格式 v2 去掉机身名、来源确认与逐张确认，仍可读取 v1 项目；默认官方来源是输入约定，不是 EXIF 检测结论。

源码许可见 `LICENSE.txt`。依赖许可证在 Windows 包的 `licenses` 目录，Unicorn 为 LGPL-2.1 系列许可，动态库与 Python 包独立随包提供；来源与版本见 `THIRD_PARTY.txt`。

内置原厂固件的版权归原权利人，工具源码的 MIT 许可不适用于该固件。`w3cal/assets/FPUPDATE.DAT` 是未经改动的底包，不含任何人的专用校色参数。
