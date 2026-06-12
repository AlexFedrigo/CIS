import serial
import time

PORT = "/dev/ttyUSB0"
BAUD = 19200
CRC_EOP = b"\x20"

FLASH_SIZE = 32768
PAGE_SIZE = 128
EEPROM_SIZE = 1024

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

sig = bytes(universal(0x30, 0x00, a, 0x00) for a in (0, 1, 2))
print("Assinatura:", sig.hex(" ").upper())

low_fuse = universal(0x50, 0x00, 0x00, 0x00)
high_fuse = universal(0x58, 0x08, 0x00, 0x00)
ext_fuse = universal(0x50, 0x08, 0x00, 0x00)
lock_bits = universal(0x58, 0x00, 0x00, 0x00)
print(f"Fuses: low=0x{low_fuse:02X} high=0x{high_fuse:02X} ext=0x{ext_fuse:02X} lock=0x{lock_bits:02X}")

# read flash
flash = bytearray()
n_pages = FLASH_SIZE // PAGE_SIZE
words_per_page = PAGE_SIZE // 2
print(f"\nLendo flash ({FLASH_SIZE} bytes)...")
for page in range(n_pages):
    word_addr = page * words_per_page
    r = cmd(bytes([0x55, word_addr & 0xFF, (word_addr >> 8) & 0xFF]) + CRC_EOP, 2)
    assert r == b"\x14\x10"
    hi = (PAGE_SIZE >> 8) & 0xFF
    lo = PAGE_SIZE & 0xFF
    r = cmd(bytes([0x74, hi, lo, ord('F')]) + CRC_EOP, PAGE_SIZE + 2)
    assert len(r) == PAGE_SIZE + 2 and r[0] == 0x14 and r[-1] == 0x10
    flash.extend(r[1:-1])
    if page % 64 == 0 or page == n_pages - 1:
        print(f"  pagina {page+1}/{n_pages}")

# read eeprom
print(f"\nLendo EEPROM ({EEPROM_SIZE} bytes)...")
r = cmd(bytes([0x55, 0x00, 0x00]) + CRC_EOP, 2)
assert r == b"\x14\x10"
hi = (EEPROM_SIZE >> 8) & 0xFF
lo = EEPROM_SIZE & 0xFF
r = cmd(bytes([0x74, hi, lo, ord('E')]) + CRC_EOP, EEPROM_SIZE + 2)
assert len(r) == EEPROM_SIZE + 2 and r[0] == 0x14 and r[-1] == 0x10
eeprom = r[1:-1]

cmd(b"\x51" + CRC_EOP, 2, "LEAVE_PROGMODE")
ser.close()

orig_flash = open("firmware_trocador_original.bin", "rb").read()
orig_eeprom = open("eeprom_trocador_original.bin", "rb").read()

print("\n--- RESULTADO ---")
print("Flash igual ao original? ", bytes(flash) == orig_flash)
print("EEPROM igual ao original?", bytes(eeprom) == orig_eeprom)

with open("flash_chip_novo_verify.bin", "wb") as f:
    f.write(flash)
with open("eeprom_chip_novo_verify.bin", "wb") as f:
    f.write(eeprom)
