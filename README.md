# ILI9341 SPI 屏幕驱动 for Radxa Cubie A7z

> 本驱动让你在 Radxa Cubie A7z（或任何支持标准 Linux SPI + gpiod 的开发板）上快速点亮 MSP2807（ILI9341）2.8寸屏幕。

---

## 🚀 五步点亮屏幕

### 1. 克隆 / 复制代码到板子上
```bash
# 如果你还没有项目目录，可以从头创建
mkdir ~/ili9341-driver && cd ~/ili9341-driver
# 然后将 driver.py 放到这个目录下
```

### 2. 安装 uv（现代化的 Python 包管理器）
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# 安装完成后重启终端或执行
exec $SHELL
```

### 3. 用 uv 创建虚拟环境并安装 spidev
```bash
cd ~/ili9341-driver
uv init --no-workspace
uv add spidev
```

### 4. 硬件接线（对照下表）
| ILI9341 屏幕引脚 | Radxa 40Pin GPIO 名称 | 物理 Pin |
|------------------|------------------------|----------|
| VCC              | 3.3V                   | 1        |
| GND              | GND                    | 9        |
| CS               | Pin 15 (gpiochip1:7)   | 15       |
| RESET            | Pin 11 (gpiochip0:33)  | 11       |
| DC               | Pin 22 (gpiochip1:5)   | 22       |
| SDI (MOSI)       | Pin 19 (MOSI)          | 19       |
| SCK              | Pin 23 (SCLK)          | 23       |
| LED              | 3.3V（或 GPIO 控制）   | 1        |

### 5. 运行测试
```bash
sudo .venv/bin/python driver.py
```
如果一切正常，屏幕将依次显示红、绿、蓝三种颜色。  
如果步骤中遇到问题，请参考下方**故障排查**部分。

---

## 📖 原理说明（给想深入理解的人）

### 为什么不使用树莓派专属的 RPi.GPIO / lgpio？
因为 Radxa Cubie A7z 不是树莓派。它的 GPIO 控制器、引脚映射完全不同。任何依赖 `RPi` 的库都会失败。  
我们直接使用 Linux 内核的标准接口：**gpiod（字符设备）** 和 **spidev**，这是所有 Linux 板子都支持的通用方法。

### 为什么用 uv？
`spidev` 是一个 C 扩展，编译时需要 Python 头文件。`uv` 自带了完整的 Python 构建环境，无需额外安装 `python3-dev`。  
而且 `uv` 创建的虚拟环境完全自包含，不用污染系统 Python。

### 为什么用 gpioset 而不是 sysfs？
你的系统内核没有 `/sys/class/gpio/export`，因为内核启用了更安全、更现代的 **gpiod 字符设备**。  
我们用 `gpioset` 命令来操作 GPIO，它直接和 `/dev/gpiochip*` 通信，简单可靠。

---

## 🛠️ 文件说明

- `driver.py`：主驱动与三色测试程序  
- `pyproject.toml`：uv 项目配置  
- `uv.lock`：依赖锁定文件（确保环境可复现）  
- `README.md`：本说明文档

---

## 🎨 如何使用驱动显示自己的内容

在 Python 脚本中导入并驱动屏幕：

```python
from driver import ILI9341
display = ILI9341()
display.init()

# 填充整个屏幕为白色 (RGB565 = 0xFFFF)
display.fill_screen(0xFFFF)

# 在指定区域绘制一个红色矩形
display.fill_rect(50, 50, 199, 269, 0xF800)

display.close()
```

**颜色格式是 RGB565**，例如：
- 纯红：`0xF800`
- 纯绿：`0x07E0`
- 纯蓝：`0x001F`
- 白色：`0xFFFF`
- 黑色：`0x0000`

---

## ❓ 故障排查

### 1. 运行 `sudo uv run ...` 时提示 `uv: command not found`
**原因**：`sudo` 找不到 `uv` 命令。  
**解决**：不使用 `sudo uv run`，而直接用虚拟环境的 Python：
```bash
sudo .venv/bin/python driver.py
```

### 2. 屏幕上没有任何显示
- **检查背光**：LED 引脚必须接到 3.3V，否则屏幕不亮。
- **检查 SPI 设备**：`ls /dev/spidev*` 应该能看到 `spidev1.0`（或你实际接的 SPI 口）。
- **确认接线**：严格按照接线表，特别注意 DC、CS、RST 不能互换。
- **复位测试**：手动将 RST 引脚先接 GND 再恢复 3.3V，看屏幕是否会闪烁复位。

### 3. 颜色不对（例如红色变成蓝色）
- **修改 MADCTL 值**：在 `driver.py` 中找到 `self._cmd_data(CMD_MADCTL, 0x48)` 这行，改为 `0x40` 试一下。

### 4. 提示 `OSError: [Errno 22] Invalid argument` 但程序继续运行
- **说明**：你的内核 SPI 驱动不支持 `no_cs` 设置，但手动 CS 依然有效，可忽略此警告。

### 5. 需要更大的显示区域或旋转屏幕？
- 修改 `driver.py` 开头的 `WIDTH` 和 `HEIGHT` 常量（默认为 240x320）。
- 修改 `MADCTL` 寄存器可实现旋转与镜像，需查阅 ILI9341 数据手册。

---

## 📌 环境信息

- 开发板：Radxa Cubie A7z (Debian Bullseye)  
- Python：3.13（由 uv 管理）  
- 依赖：`spidev` 3.8  
- 系统工具：`gpiod >= 1.6.2`（已预装）

---

## 📄 许可
本项目代码可自由使用、修改和分发。  
屏幕模块资料参考：http://www.lcdwiki.com/2.8inch_SPI_Module_ILI9341_SKU:MSP2807
