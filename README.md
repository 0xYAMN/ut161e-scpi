# ut161e-scpi

SCPI server and CLI for the UNI-T UT161E multimeter. Read, log and press
buttons over USB. Linux.

Supports the WCH CH9329 cable (USB `1a86:e429`), not the CP2110 one
(`10c4:ea80`).

## Install

```bash
pipx install .
sudo cp udev/70-ut161e.rules /etc/udev/rules.d/
sudo udevadm control --reload   # then replug the cable
```

NixOS: see [below](#nixos).

## Usage

Enable data output on the meter (long press USB, data icon shown), then:

```bash
ut161e-scpi                     # server, not needed on NixOS
```

```bash
ut161e read                     # 8.4110 V  VOLT:DC AUTO 22 V
ut161e log                      # until Ctrl+C
ut161e log -i 10 -n 100         # interval in seconds, count
ut161e log --csv > log.csv      # SI base units
ut161e press range              # auto select hz hold rel minmax minmax-off
                                # peak peak-off light
```

`--host` and `--port` select the server. Hold SELECT at power-on to disable auto
power-off.

In the CSV, `9.9e+37` means overload and `9.91e+37` no value. The meter ignores
some buttons in some modes.

## SCPI

TCP `127.0.0.1:5025`, newline terminated, `;` separated.

```bash
printf 'READ?;UNIT?;CONF?\n' | nc localhost 5025
```

| Command                 | Reply / action                             |
| ----------------------- | ------------------------------------------ |
| `*IDN?`                 | identification                             |
| `READ?` `FETC?` `MEAS?` | value; `9.9E+37` overload, `9.91E+37` none |
| `UNIT?`                 | `"V"` `"A"` `"Ohm"` `"F"` `"Hz"` `"%"`     |
| `CONF?`                 | `"VOLT:DC AUTO"`                           |
| `SENS:RANG?`            | full scale; `9.91E+37` if none             |
| `SENS:RANG:AUTO?`       | `1` auto, `0` manual                       |
| `SENS:RANG:STEP`        | RANGE button                               |
| `SENS:RANG:AUTO ON`     | AUTO button                                |
| `SYST:FLAG?`            | `HOLD` `REL` `MAX` `MIN` `PEAK` `LOWBATT`  |
| `SYST:KEY <button>`     | press button (`MINMAX_OFF` form)           |
| `SYST:ERR?`             | the connection's next error                |

No authentication: `--host` on a network address exposes the buttons too.

## Troubleshooting

| Symptom                   | Fix                                             |
| ------------------------- | ----------------------------------------------- |
| `Cannot open /dev/ut161e` | check udev rule, replug                         |
| `----`                    | meter off or data output disabled               |
| odd or missing readings   | another program (e.g. QtDMM) is using the cable |

## NixOS

```nix
# flake.nix
inputs.ut161e-scpi.url = "git+file:///path/to/ut161e-scpi";

# configuration
imports = [ inputs.ut161e-scpi.nixosModules.default ];
services.ut161e-scpi.enable = true;
```

Replug after rebuilding. The server runs as a user service while the cable is
plugged in:

```bash
systemctl --user status ut161e-scpi
```

## AI usage

This project uses AI-assisted development tools as part of the development
workflow. Not all features have been fully tested and not all code has been fully reviewed.

## Licence

GPL-3.0-or-later. Protocol after [QtDMM](https://github.com/qtdmm/QtDMM).
