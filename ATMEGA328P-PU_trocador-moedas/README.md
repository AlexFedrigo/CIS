# Clonagem de ATMEGA328P-PU (placa de trocador de moedas)

Este projeto documenta como **ler (dump) o firmware** de um ATMEGA328P-PU
retirado de uma placa de trocador de moedas e **gravar uma cópia idêntica**
em chips novos, usando um Arduino Uno como gravador ISP — tudo feito no
VS Code + PlatformIO, em Linux.

O chip original tinha a perna 28 (PC5 / ADC5 / SCL) quebrada/aberta. Esse
pino **não faz parte** da interface SPI de gravação (RESET, MOSI, MISO,
SCK, VCC, GND, cristal), então não impediu a leitura do firmware.

## Pinout do ATMEGA328P-PU (DIP-28)

![Pinout ATMEGA328P-PU](pinout_atmega328p.png)

## Resultado

- Firmware (32 KB), EEPROM (1 KB), fuses e lock bits foram lidos do chip
  original e gravados **com sucesso** em **dois chips novos**, com
  verificação byte-a-byte (100% idêntico).

## Hardware usado

- Arduino Uno (gravador ISP)
- 3x ATMEGA328P-PU (DIP-28): 1 original (perna 28 quebrada, com o firmware),
  2 novos/em branco
- Cristal 16 MHz (HC49) + 2x capacitores de 22pF
- Capacitor eletrolítico de 10µF (para desabilitar o auto-reset do Uno)
- Protoboard e jumpers

## Ligações (Uno -> ATMEGA328P-PU, DIP-28)

| Arduino Uno          | ATMEGA328P-PU (pino) | Função          |
|-----------------------|----------------------|-----------------|
| Pino 10               | Pino 1 (PC6/RESET)   | RESET           |
| Pino 11 (MOSI)        | Pino 17 (PB3/MOSI)   | MOSI            |
| Pino 12 (MISO)        | Pino 18 (PB4/MISO)   | MISO            |
| Pino 13 (SCK)         | Pino 19 (PB5/SCK)    | SCK             |
| 5V                    | Pino 7 (VCC) e 20 (AVCC) | Alimentação |
| GND                   | Pino 8 e 22 (GND)    | Terra           |

Cristal 16MHz entre os pinos 9 (XTAL1) e 10 (XTAL2) do ATMEGA328P, com um
capacitor de 22pF de cada perna do cristal para o GND.

Capacitor de 10µF entre o pino RESET do Arduino Uno e GND, para impedir
que o próprio Uno seja resetado ao abrir a porta serial (auto-reset),
preservando a sessão de programação.

## Estrutura do projeto

```
arduino_isp/
├── platformio.ini
├── src/
│   └── ArduinoISP.ino          # sketch gravador (Arduino como ISP)
├── dump_flash.py                # le a flash (32KB) do chip conectado
├── dump_extra.py                # le fuses, lock bits e EEPROM
├── write_chip.py                # apaga e grava flash+eeprom+fuses+lock no chip novo
├── finish_write.py              # retoma a gravacao a partir da EEPROM (caso write_chip.py pare)
├── verify_chip.py               # le de volta e compara com o firmware original
├── firmware_trocador_original.bin   # firmware original (32KB) - BACKUP IMPORTANTE
├── eeprom_trocador_original.bin     # EEPROM original (1KB)
└── fuses_trocador_original.txt      # fuses/lock bits originais
```

## Por que scripts Python em vez de avrdude?

O `avrdude` (testado nas versões 7.1 e 6.3) não conseguiu sincronizar
corretamente com o adaptador USB-serial usado neste setup (sempre
retornava `device signature = 0x000000` e erros de protocolo), mesmo com
o hardware/sketch funcionando perfeitamente. Os scripts Python aqui falam
diretamente o protocolo **STK500v1** (o mesmo que o `ArduinoISP.ino`
implementa) via `pyserial`, e funcionaram sem nenhum problema.

## Passo a passo

### 1. Gravar o sketch ArduinoISP no Uno

Com o Arduino Uno conectado (sem o ATMEGA328P-alvo ligado ainda):

```bash
cd arduino_isp
~/.platformio/penv/bin/platformio run -t upload
```

### 2. Montar o circuito

Conecte o ATMEGA328P-alvo conforme a tabela de ligações acima, com o
cristal e os capacitores.

### 3. Ler (dump) um chip

```bash
~/.platformio/penv/bin/python dump_flash.py saida.bin
~/.platformio/penv/bin/python dump_extra.py   # gera eeprom + fuses
```

### 4. Gravar um chip novo

Troque para o chip em branco (mantendo as mesmas ligações) e rode:

```bash
~/.platformio/penv/bin/python write_chip.py
```

Esse script:
1. Confere a assinatura do chip (`1E 95 0F` = ATmega328P)
2. **Aborta automaticamente** se detectar que o chip conectado já tem o
   firmware original (proteção contra apagar o chip original por engano)
3. Apaga o chip (chip erase)
4. Grava a flash (256 páginas de 128 bytes)
5. Grava a EEPROM (32 blocos de 32 bytes)
6. Grava os fuses (clock, brown-out, bootloader) e lock bits
7. Verifica fuses/lock bits gravados

Se o script parar durante a gravação da EEPROM (timeout), rode
`finish_write.py` para retomar a partir dali (a flash já gravada não é
afetada).

### 5. Verificar

```bash
~/.platformio/penv/bin/python verify_chip.py
```

Lê de volta a flash e a EEPROM do chip gravado e compara byte-a-byte com
`firmware_trocador_original.bin` / `eeprom_trocador_original.bin`.

## Fuses originais (replicados nos chips novos)

```
low_fuse      = 0xFF   -> cristal externo 16MHz (low power oscillator)
high_fuse     = 0xDE   -> bootloader de 256 words (BOOTRST ativo)
extended_fuse = 0xFD   -> brown-out detection em 2.7V
lock_bits     = 0xCF   -> protege secao do bootloader, sem bloqueio de leitura/gravacao ISP
```

## Observações importantes

- O buffer serial do Arduino é de 64 bytes. Comandos `PROG_PAGE` para a
  EEPROM precisam ser pequenos (`EEPROM_CHUNK = 32`) porque o sketch grava
  byte a byte com 45ms de delay — comandos maiores enchem o buffer e
  causam deadlock (script e Arduino esperando um pelo o outro
  indefinidamente). Se isso acontecer, basta desconectar/reconectar o
  cabo USB do Arduino (a flash já gravada não é afetada) e rodar
  `finish_write.py`.
