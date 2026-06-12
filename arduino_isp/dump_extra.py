import serial
import time
import sys

PORT = "/dev/ttyUSB0"
BAUD = 19200
CRC_EOP = b"\x20"

EEPROM_SIZE = 1024

ser = serial.Serial(PORT, BAUD, timeout=2)
time.sleep(0.5)
ser.reset_input_buffer()
ser.reset_output_buffer()


def cmd(data, nread, label=None):
    ser.write(data)
    resp = ser.read(nread)
    if label:
        print(f"{label:20s} TX={data.hex(' ')}  RX={resp.hex(' ')}")
    return resp


def universal(b1, b2, b3, b4):
    r = cmd(bytes([0x56, b1, b2, b3, b4]) + CRC_EOP, 3)
    assert r[0] == 0x14 and r[2] == 0x10, f"universal falhou: {r.hex()}"
    return r[1]


# sync (twice)
cmd(b"\x30" + CRC_EOP, 2)
r = cmd(b"\x30" + CRC_EOP, 2, "GET_SYNC")
assert r == b"\x14\x10"

device_params = bytes([
    0x86, 0x00, 0x01, 0x01, 0x01, 0x01, 0x01, 0x03,
    0xD7, 0xC2, 0xD7, 0xC2, 0x00, 0x80, 0x04, 0x00,
    0x00, 0x00, 0x80, 0x00,
])
r = cmd(b"\x42" + device_params + CRC_EOP, 2, "SET_DEVICE")
assert r == b"\x14\x10"

r = cmd(b"\x50" + CRC_EOP, 2, "ENTER_PROGMODE")
assert r == b"\x14\x10"

# Fuses and lock bits
low_fuse = universal(0x50, 0x00, 0x00, 0x00)
high_fuse = universal(0x58, 0x08, 0x00, 0x00)
ext_fuse = universal(0x50, 0x08, 0x00, 0x00)
lock_bits = universal(0x58, 0x00, 0x00, 0x00)

print()
print(f"Low Fuse      = 0x{low_fuse:02X}")
print(f"High Fuse     = 0x{high_fuse:02X}")
print(f"Extended Fuse = 0x{ext_fuse:02X}")
print(f"Lock bits     = 0x{lock_bits:02X}")

# EEPROM: LOAD_ADDRESS word=0, READ_PAGE length=1024 memtype='E'
r = cmd(bytes([0x55, 0x00, 0x00]) + CRC_EOP, 2, "LOAD_ADDRESS 0")
assert r == b"\x14\x10"

hi = (EEPROM_SIZE >> 8) & 0xFF
lo = EEPROM_SIZE & 0xFF
r = cmd(bytes([0x74, hi, lo, ord('E')]) + CRC_EOP, EEPROM_SIZE + 2)
assert len(r) == EEPROM_SIZE + 2 and r[0] == 0x14 and r[-1] == 0x10, f"EEPROM read falhou: len={len(r)}"
eeprom = r[1:-1]

cmd(b"\x51" + CRC_EOP, 2, "LEAVE_PROGMODE")
ser.close()

with open("eeprom_trocador_original.bin", "wb") as f:
    f.write(eeprom)

print()
print(f"EEPROM ({EEPROM_SIZE} bytes) salva em eeprom_trocador_original.bin")
print("EEPROM bytes 0xFF:", eeprom.count(0xFF), f"({100*eeprom.count(0xFF)/len(eeprom):.1f}%)")
print("Primeiros 32 bytes:", eeprom[:32].hex(" "))

with open("fuses_trocador_original.txt", "w") as f:
    f.write(f"low_fuse=0x{low_fuse:02X}\n")
    f.write(f"high_fuse=0x{high_fuse:02X}\n")
    f.write(f"extended_fuse=0x{ext_fuse:02X}\n")
    f.write(f"lock_bits=0x{lock_bits:02X}\n")
print("Fuses salvos em fuses_trocador_original.txt")
