#!/usr/bin/env python3
"""
ILI9341 SPI 显示屏驱动 —— 第一性原理版本
适用于 Radxa Cubie A7z (Debian Bullseye, gpiod)

依赖：
  - spidev (SPI通信，通过 uv 安装)
  - gpiod 命令行工具 (gpioset，系统自带)
  - 无需任何第三方 Python GPIO 库，完全使用 Linux 内核标准接口

用法：
  sudo /home/radxa/ili9341-driver/.venv/bin/python driver.py
"""

import spidev
import time
import subprocess

# ============================================================
# 引脚映射 (已根据你的 gpiofind 结果填好，无需修改)
#   格式: (gpiochip编号, line偏移)
# ============================================================
GPIO_CS  = (1, 7)   # PIN_15, 片选
GPIO_DC  = (1, 5)   # PIN_22, 数据/命令切换
GPIO_RST = (0, 33)  # PIN_11, 硬件复位

SPI_BUS    = 1
SPI_DEVICE = 0
SPI_SPEED  = 24_000_000   # 24 MHz
# ============================================================

def gpio_write(pin, value):
    """
    设置一个 GPIO 引脚的输出电平。
    pin: (chip, line) 元组
    value: 0 或 1
    """
    chip, line = pin
    val_str = "1" if value else "0"
    subprocess.run(
        ["gpioset", "--mode=exit", f"gpiochip{chip}", f"{line}={val_str}"],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

def gpio_init():
    """将三个引脚初始化为输出，并设为默认高电平"""
    gpio_write(GPIO_CS, 1)
    gpio_write(GPIO_DC, 1)
    gpio_write(GPIO_RST, 1)
    print(f"GPIO 初始化完成: CS=gpiochip1:7, DC=gpiochip1:5, RST=gpiochip0:33")

# ---------- ILI9341 命令常量 ----------
CMD_SWRESET  = 0x01
CMD_SLPOUT   = 0x11
CMD_GAMMASET = 0x26
CMD_DISPON   = 0x29
CMD_CASET    = 0x2A
CMD_PASET    = 0x2B
CMD_RAMWR    = 0x2C
CMD_MADCTL   = 0x36
CMD_COLMOD   = 0x3A
CMD_FRMCTR1  = 0xB1
CMD_DFUNCTR  = 0xB6
CMD_PWCTR1   = 0xC0
CMD_PWCTR2   = 0xC1
CMD_VMCTR1   = 0xC5
CMD_VMCTR2   = 0xC7
CMD_GMCTRP1  = 0xE0
CMD_GMCTRN1  = 0xE1

WIDTH  = 240
HEIGHT = 320

class ILI9341:
    def __init__(self):
        gpio_init()

        # 初始化 SPI
        self.spi = spidev.SpiDev()
        self.spi.open(SPI_BUS, SPI_DEVICE)
        self.spi.max_speed_hz = SPI_SPEED
        self.spi.mode = 0b00

        # 尝试禁用内核片选，如果驱动不支持则跳过
        try:
            self.spi.no_cs = True
        except OSError as e:
            print(f"警告：无法设置 no_cs ({e})，但手动 CS 仍将工作")

        # 一些驱动需要显式禁用三线模式
        try:
            self.spi.threewire = False
        except OSError:
            pass

        print(f"SPI 初始化完成: /dev/spidev{SPI_BUS}.{SPI_DEVICE} @ {SPI_SPEED//1_000_000}MHz")

    def _cmd(self, byte: int):
        """发送命令字节 (CS=0, DC=0)"""
        gpio_write(GPIO_CS, 0)
        gpio_write(GPIO_DC, 0)
        self.spi.xfer2([byte])
        gpio_write(GPIO_CS, 1)

    def _data(self, data):
        """发送数据字节 (CS=0, DC=1)"""
        gpio_write(GPIO_CS, 0)
        gpio_write(GPIO_DC, 1)
        if isinstance(data, int):
            self.spi.xfer2([data])
        else:
            chunk = list(data)
            for i in range(0, len(chunk), 4096):
                self.spi.xfer2(chunk[i:i+4096])
        gpio_write(GPIO_CS, 1)

    def _cmd_data(self, cmd: int, *params):
        self._cmd(cmd)
        if params:
            self._data(list(params))

    def reset(self):
        gpio_write(GPIO_RST, 1)
        time.sleep(0.05)
        gpio_write(GPIO_RST, 0)   # 拉低复位
        time.sleep(0.05)
        gpio_write(GPIO_RST, 1)
        time.sleep(0.15)
        print("硬件复位完成")

    def init(self):
        self.reset()
        self._cmd(CMD_SWRESET)
        time.sleep(0.15)
        self._cmd(CMD_SLPOUT)
        time.sleep(0.15)

        self._cmd_data(CMD_FRMCTR1, 0x00, 0x1B)
        self._cmd_data(CMD_DFUNCTR, 0x0A, 0x82, 0x27)
        self._cmd_data(CMD_PWCTR1, 0x23)
        self._cmd_data(CMD_PWCTR2, 0x10)
        self._cmd_data(CMD_VMCTR1, 0x3E, 0x28)
        self._cmd_data(CMD_VMCTR2, 0x86)

        # MADCTL: MX=1 水平镜像, BGR=1 颜色顺序蓝绿红 (如果红蓝反了可以改成0x40)
        self._cmd_data(CMD_MADCTL, 0x48)
        self._cmd_data(CMD_COLMOD, 0x55)   # 16位 RGB565

        self._cmd_data(CMD_GAMMASET, 0x01)
        self._cmd_data(CMD_GMCTRP1,
            0x0F,0x31,0x2B,0x0C,0x0E,0x08,
            0x4E,0xF1,0x37,0x07,0x10,0x03,0x0E,0x09,0x00)
        self._cmd_data(CMD_GMCTRN1,
            0x00,0x0E,0x14,0x03,0x11,0x07,
            0x31,0xC1,0x48,0x08,0x0F,0x0C,0x31,0x36,0x0F)

        self._cmd(CMD_DISPON)
        time.sleep(0.15)
        print("ILI9341 初始化完成")

    def set_window(self, x0, y0, x1, y1):
        self._cmd_data(CMD_CASET,
            (x0 >> 8) & 0xFF, x0 & 0xFF,
            (x1 >> 8) & 0xFF, x1 & 0xFF)
        self._cmd_data(CMD_PASET,
            (y0 >> 8) & 0xFF, y0 & 0xFF,
            (y1 >> 8) & 0xFF, y1 & 0xFF)
        self._cmd(CMD_RAMWR)

    def fill_rect(self, x0, y0, x1, y1, color):
        self.set_window(x0, y0, x1, y1)
        hi = (color >> 8) & 0xFF
        lo = color & 0xFF
        count = (x1 - x0 + 1) * (y1 - y0 + 1)
        self._data([hi, lo] * count)

    def fill_screen(self, color):
        self.fill_rect(0, 0, WIDTH-1, HEIGHT-1, color)

    def close(self):
        self.spi.close()
        print("SPI 已关闭")
        # gpioset --mode=exit 在进程退出后会自动释放引脚，无须手动操作

if __name__ == "__main__":
    print("=" * 40)
    print("ILI9341 三色测试 (第一性原理版)")
    print("=" * 40)

    display = ILI9341()
    display.init()

    print("红屏 (2秒)...")
    display.fill_screen(0xF800)
    time.sleep(2)

    print("绿屏 (2秒)...")
    display.fill_screen(0x07E0)
    time.sleep(2)

    print("蓝屏 (2秒)...")
    display.fill_screen(0x001F)
    time.sleep(2)

    print("测试完成")
    display.close()
