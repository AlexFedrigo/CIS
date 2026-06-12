import serial
import time
import sys

PORT = "/dev/ttyUSB0"
BAUD = 19200
CRC_EOP = b"\x20"

FLASH_SIZE = 32768   # ATmega328P: 32KB
PAGE_SIZE = 128      # bytes per page (64 words)

OUT_FILE = sys.argv[1] if len(sys.argv) > 1 else "flash_dump.bin"

ser = serial.Serial(PORT, BAUD, timeout=2)
time.sleep(0.5)
ser.reset_input_buffer()
ser.reset_output_buffer()


def cmd(data, nread, label=None):
    ser.write(data)
    resp = ser.read(nread)
    if label:
        print(f"{label:20s} TX={data.hex(' ')}  RX(len={len(resp)})={resp[:8].hex(' ')}...")
    return resp


# sync (twice, first may be lost)
cmd(b"\x30" + CRC_EOP, 2)
r = cmd(b"\x30" + CRC_EOP, 2, "GET_SYNC")
assert r == b"\x14\x10", f"sync falhou: {r.hex()}"

device_params = bytes([
    0x86, 0x00, 0x01, 0x01, 0x01, 0x01, 0x01, 0x03,
    0xD7, 0xC2, 0xD7, 0xC2, 0x00, 0x80, 0x04, 0x00,
    0x00, 0x00, 0x80, 0x00,
])
r = cmd(b"\x42" + device_params + CRC_EOP, 2, "SET_DEVICE")
assert r == b"\x14\x10", f"set_device falhou: {r.hex()}"

r = cmd(b"\x50" + CRC_EOP, 2, "ENTER_PROGMODE")
assert r == b"\x14\x10", f"enter_progmode falhou: {r.hex()}"

# read signature to confirm chip present
sig = bytearray()
for addr in [0, 1, 2]:
    r = cmd(b"\x56\x30\x00" + bytes([addr]) + b"\x00" + CRC_EOP, 3)
    sig.append(r[1])
print("Assinatura:", sig.hex(" ").upper())
assert bytes(sig) == b"\x1e\x95\x0f", f"assinatura inesperada: {sig.hex()}"

# read flash, page by page
flash = bytearray()
n_pages = FLASH_SIZE // PAGE_SIZE
words_per_page = PAGE_SIZE // 2

print(f"Lendo {FLASH_SIZE} bytes em {n_pages} paginas de {PAGE_SIZE} bytes...")
for page in range(n_pages):
    word_addr = page * words_per_page

    # Cmnd_STK_LOAD_ADDRESS 'U' (0x55): word address, low byte first
    r = cmd(bytes([0x55, word_addr & 0xFF, (word_addr >> 8) & 0xFF]) + CRC_EOP, 2)
    if r != b"\x14\x10":
        raise RuntimeError(f"LOAD_ADDRESS pagina {page} falhou: {r.hex()}")

    # Cmnd_STK_READ_PAGE 't' (0x74): length big-endian (2 bytes) + memtype 'F' + CRC_EOP
    hi = (PAGE_SIZE >> 8) & 0xFF
    lo = PAGE_SIZE & 0xFF
    r = cmd(bytes([0x74, hi, lo, ord('F')]) + CRC_EOP, PAGE_SIZE + 2)
    if len(r) != PAGE_SIZE + 2 or r[0] != 0x14 or r[-1] != 0x10:
        raise RuntimeError(f"READ_PAGE pagina {page} falhou: len={len(r)} {r.hex()}")

    flash.extend(r[1:-1])

    if page % 32 == 0 or page == n_pages - 1:
        print(f"  pagina {page+1}/{n_pages}")

# leave progmode
cmd(b"\x51" + CRC_EOP, 2, "LEAVE_PROGMODE")
ser.close()

with open(OUT_FILE, "wb") as f:
    f.write(flash)

print(f"\nOK! {len(flash)} bytes salvos em {OUT_FILE}")
print("Primeiros 32 bytes:", flash[:32].hex(" "))
print("Ultimos 32 bytes:  ", flash[-32:].hex(" "))
