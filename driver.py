#!/usr/bin/env python3
"""
ILI9341 底层驱动 —— 最终稳定版（基于 ctypes + spidev）
零进程开销 GPIO 控制，帧率可达硬件极限。
"""

import spidev
import time
import ctypes

# ========== 加载 libgpiod ==========
_lib = ctypes.cdll.LoadLibrary("libgpiod.so.2")

# 类型定义
_gpiod_chip_ptr = ctypes.c_void_p
_gpiod_line_ptr = ctypes.c_void_p

_lib.gpiod_chip_open.argtypes = [ctypes.c_char_p]
_lib.gpiod_chip_open.restype = _gpiod_chip_ptr

_lib.gpiod_chip_get_line.argtypes = [_gpiod_chip_ptr, ctypes.c_uint]
_lib.gpiod_chip_get_line.restype = _gpiod_line_ptr

_lib.gpiod_line_request_output.argtypes = [_gpiod_line_ptr, ctypes.c_char_p, ctypes.c_int]
_lib.gpiod_line_request_output.restype = ctypes.c_int

_lib.gpiod_line_set_value.argtypes = [_gpiod_line_ptr, ctypes.c_int]
_lib.gpiod_line_set_value.restype = ctypes.c_int

_lib.gpiod_chip_close.argtypes = [_gpiod_chip_ptr]
_lib.gpiod_chip_close.restype = None

# ========== 引脚配置 ==========
GPIO_CHIP_DC  = b"/dev/gpiochip1"
GPIO_LINE_DC  = 5
GPIO_CHIP_RST = b"/dev/gpiochip0"
GPIO_LINE_RST = 33

# 硬件 CS 已接到 Pin24，由 SPI 控制器自动管理

SPI_BUS    = 1
SPI_DEVICE = 0
SPI_SPEED  = 40_000_000

# ========== ILI9341 命令 ==========
CMD_SWRESET  = 0x01; CMD_SLPOUT   = 0x11; CMD_GAMMASET = 0x26; CMD_DISPON   = 0x29
CMD_CASET    = 0x2A; CMD_PASET    = 0x2B; CMD_RAMWR    = 0x2C; CMD_MADCTL   = 0x36
CMD_COLMOD   = 0x3A; CMD_FRMCTR1  = 0xB1; CMD_DFUNCTR  = 0xB6; CMD_PWCTR1   = 0xC0
CMD_PWCTR2   = 0xC1; CMD_VMCTR1   = 0xC5; CMD_VMCTR2   = 0xC7; CMD_GMCTRP1  = 0xE0
CMD_GMCTRN1  = 0xE1

WIDTH, HEIGHT = 240, 320

class ILI9341:
    def __init__(self):
        # GPIO DC 初始化
        self._chip_dc = _lib.gpiod_chip_open(GPIO_CHIP_DC)
        self._line_dc = _lib.gpiod_chip_get_line(self._chip_dc, GPIO_LINE_DC)
        _lib.gpiod_line_request_output(self._line_dc, b"DC", 1)   # 初始高电平

        # GPIO RST 初始化
        self._chip_rst = _lib.gpiod_chip_open(GPIO_CHIP_RST)
        self._line_rst = _lib.gpiod_chip_get_line(self._chip_rst, GPIO_LINE_RST)
        _lib.gpiod_line_request_output(self._line_rst, b"RST", 1)

        # SPI
        self.spi = spidev.SpiDev()
        self.spi.open(SPI_BUS, SPI_DEVICE)
        self.spi.max_speed_hz = SPI_SPEED
        self.spi.mode = 0b00

    # ---- 超快 GPIO 切换 (C 函数调用，~0.3 µs) ----
    def _dc(self, val):
        _lib.gpiod_line_set_value(self._line_dc, val)

    def _rst(self, val):
        _lib.gpiod_line_set_value(self._line_rst, val)

    # ---- SPI 传输 ----
    def _cmd(self, byte):
        self._dc(0)
        self.spi.xfer2([byte])
        self._dc(1)   # 恢复数据模式，为后续数据传输准备

    def _data(self, data):
        # DC 已经在高电平（由 _cmd 末尾拉高，或连续数据时保持）
        if isinstance(data, int):
            self.spi.xfer2([data])
        else:
            chunk = list(data)
            for i in range(0, len(chunk), 4096):
                self.spi.xfer2(chunk[i:i+4096])

    def _cmd_data(self, cmd, *params):
        self._cmd(cmd)
        if params:
            self._data(list(params))

    # ---- 初始化序列 ----
    def reset(self):
        self._rst(1); time.sleep(0.05)
        self._rst(0); time.sleep(0.05)
        self._rst(1); time.sleep(0.15)

    def init(self):
        self.reset()
        self._cmd(CMD_SWRESET); time.sleep(0.15)
        self._cmd(CMD_SLPOUT); time.sleep(0.15)
        self._cmd_data(CMD_FRMCTR1, 0x00, 0x1B)
        self._cmd_data(CMD_DFUNCTR, 0x0A, 0x82, 0x27)
        self._cmd_data(CMD_PWCTR1, 0x23)
        self._cmd_data(CMD_PWCTR2, 0x10)
        self._cmd_data(CMD_VMCTR1, 0x3E, 0x28)
        self._cmd_data(CMD_VMCTR2, 0x86)
        self._cmd_data(CMD_MADCTL, 0x48)
        self._cmd_data(CMD_COLMOD, 0x55)
        self._cmd_data(CMD_GAMMASET, 0x01)
        self._cmd_data(CMD_GMCTRP1,
            0x0F,0x31,0x2B,0x0C,0x0E,0x08,
            0x4E,0xF1,0x37,0x07,0x10,0x03,0x0E,0x09,0x00)
        self._cmd_data(CMD_GMCTRN1,
            0x00,0x0E,0x14,0x03,0x11,0x07,
            0x31,0xC1,0x48,0x08,0x0F,0x0C,0x31,0x36,0x0F)
        self._cmd(CMD_DISPON)
        time.sleep(0.15)

    # ---- 绘图原语 ----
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
        _lib.gpiod_chip_close(self._chip_dc)
        _lib.gpiod_chip_close(self._chip_rst)
