import serial
import time
import sys

PORT = "/dev/ttyUSB0"
BAUD = 19200
CRC_EOP = b"\x20"

EEPROM_FILE = "eeprom_trocador_original.bin"

LOW_FUSE = 0xFF
HIGH_FUSE = 0xDE
EXT_FUSE = 0xFD
LOCK_BITS = 0xCF

EEPROM_SIZE = 1024
EEPROM_CHUNK = 32  # <= 64 (buffer serial do Arduino) menos cabecalho/CRC

ser = serial.Serial(PORT, BAUD, timeout=5)
time.sleep(0.5)
ser.reset_input_buffer()
ser.reset_output_buffer()


def cmd(data, nread, label=None):
    ser.write(data)
    resp = ser.read(nread)
    if label:
        ok = (len(resp) >= 2 and resp[0] == 0x14 and resp[-1] == 0x10)
        print(f"{label:24s} {'OK' if ok else 'FALHOU resp=' + resp.hex(' ')}")
    return resp


def universal(b1, b2, b3, b4):
    r = cmd(bytes([0x56, b1, b2, b3, b4]) + CRC_EOP, 3)
    assert r[0] == 0x14 and r[2] == 0x10, f"universal falhou: {r.hex()}"
    return r[1]


eeprom_data = open(EEPROM_FILE, "rb").read()
assert len(eeprom_data) == EEPROM_SIZE

# re-sync (twice)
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

# pmode ja deve estar ativo (no-op se ja estiver)
r = cmd(b"\x50" + CRC_EOP, 2, "ENTER_PROGMODE")
assert r == b"\x14\x10"

# Gravar EEPROM (todos os blocos, sobrescrever bloco 0 nao tem problema)
print(f"\nGravando EEPROM ({EEPROM_SIZE} bytes em blocos de {EEPROM_CHUNK})...")
n_chunks = EEPROM_SIZE // EEPROM_CHUNK
for c in range(n_chunks):
    byte_addr = c * EEPROM_CHUNK
    word_addr = byte_addr // 2
    r = cmd(bytes([0x55, word_addr & 0xFF, (word_addr >> 8) & 0xFF]) + CRC_EOP, 2)
    assert r == b"\x14\x10", f"LOAD_ADDRESS eeprom bloco {c} falhou: {r.hex()}"

    chunk = eeprom_data[byte_addr:byte_addr + EEPROM_CHUNK]
    hi = (EEPROM_CHUNK >> 8) & 0xFF
    lo = EEPROM_CHUNK & 0xFF
    r = cmd(bytes([0x64, hi, lo, ord('E')]) + chunk + CRC_EOP, 2)
    assert r == b"\x14\x10", f"PROG_PAGE eeprom bloco {c} falhou: {r.hex()}"
    print(f"  bloco {c+1}/{n_chunks}")

# Gravar fuses
print("\nGravando fuses...")
universal(0xAC, 0xA0, 0x00, LOW_FUSE)
time.sleep(0.02)
universal(0xAC, 0xA8, 0x00, HIGH_FUSE)
time.sleep(0.02)
universal(0xAC, 0xA4, 0x00, EXT_FUSE)
time.sleep(0.02)

low_r = universal(0x50, 0x00, 0x00, 0x00)
high_r = universal(0x58, 0x08, 0x00, 0x00)
ext_r = universal(0x50, 0x08, 0x00, 0x00)
print(f"  Low Fuse:      gravado=0x{LOW_FUSE:02X}  lido=0x{low_r:02X}")
print(f"  High Fuse:     gravado=0x{HIGH_FUSE:02X}  lido=0x{high_r:02X}")
print(f"  Extended Fuse: gravado=0x{EXT_FUSE:02X}  lido=0x{ext_r:02X}")
assert (low_r, high_r, ext_r) == (LOW_FUSE, HIGH_FUSE, EXT_FUSE), "fuses nao bateram!"

# Gravar lock bits (por ultimo)
print("\nGravando lock bits...")
universal(0xAC, 0xE0, 0x00, LOCK_BITS)
time.sleep(0.02)
lock_r = universal(0x58, 0x00, 0x00, 0x00)
print(f"  Lock bits: gravado=0x{LOCK_BITS:02X}  lido=0x{lock_r:02X}")

cmd(b"\x51" + CRC_EOP, 2, "LEAVE_PROGMODE")
ser.close()
print("\nGravacao concluida!")
