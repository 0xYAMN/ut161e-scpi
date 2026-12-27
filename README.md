# ut161e-scpi

Reads a UNI-T UT161E multimeter over its USB cable and serves the readings as
SCPI. Comes with a command line logger. Linux only.

- `ut161e-scpi`: SCPI server on `127.0.0.1:5025`
- `scpi-log [host] [port]`: prints the readings in the terminal
- `scpi-ctl <button>`: presses a button of the meter

## Hardware

The UT-D09 cable with a WCH CH9329 chip (USB `1a86:e429`). The CP2110 version
of the cable (`10c4:ea80`) is not supported.

On the meter, insert the USB module and check that the data icon is shown
(long press the USB button). To disable auto power-off, hold SELECT while
turning the meter on.

## NixOS

```nix
# flake.nix
inputs.ut161e-scpi = {
  url = "path:/home/you/DEV/ut161e-scpi"; # or the URL of your git repository
  inputs.nixpkgs.follows = "nixpkgs";
};

# in the system's modules
imports = [ inputs.ut161e-scpi.nixosModules.default ];
services.ut161e-scpi.enable = true;
```

Plug the cable in (again) after the first switch. The bridge then starts by
itself and stops when the cable is unplugged.

```bash
systemctl --user status ut161e-scpi
```

## Logging

```bash
scpi-log                      # until Ctrl+C
scpi-log -n 10 -i 1           # 10 readings, one per second
scpi-log --csv > log.csv      # CSV in SI base units
```

In the CSV, `9.9e+37` means overload and `9.91e+37` no value.

## Buttons

```bash
scpi-ctl range    # also: auto select hz hold rel minmax minmax-off
scpi-ctl auto     #       peak peak-off light
```

Over SCPI: `SYST:KEY <button>` (with `_` instead of `-`), `SENS:RANG:STEP` and
`SENS:RANG:AUTO ON`. `SYST:ERR?` reports a refused command. The dial can only
be turned by hand, and the meter ignores some buttons in some modes.

## Queries

One or more per line, separated by `;`, over a raw TCP socket.

| Query | Reply |
|---|---|
| `*IDN?` | identification |
| `READ?` `FETC?` `MEAS?` | value in SI base units; `9.9E+37` overload, `9.91E+37` no value |
| `UNIT?` | `"V"`, `"A"`, `"Ohm"`, `"F"`, `"Hz"`, `"%"` |
| `CONF?` | function, range mode and full scale, e.g. `"VOLT:DC AUTO 22 V"` |

```bash
printf 'READ?;UNIT?;CONF?\n' | nc localhost 5025
```

There is no authentication: whoever reaches the port can press the buttons.
Do not read the same cable with QtDMM at the same time.

## Development

```bash
nix develop
python -m unittest discover -s tests
nix build
```

## Credits and licence

GPL-3.0-or-later. The meter protocol follows
[QtDMM](https://github.com/qtdmm/QtDMM).
