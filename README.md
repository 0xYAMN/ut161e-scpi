# ut161e-scpi

Reads a UNI-T UT161E multimeter over its USB cable and serves the readings as
SCPI. Comes with a command line logger. Linux only.

- `ut161e-scpi`: SCPI server on `127.0.0.1:5025`
- `ut161e`: reads, logs and presses buttons through the server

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

## Command line

```bash
ut161e read                   # one reading
ut161e log                    # until Ctrl+C
ut161e log -n 10 -i 1         # 10 readings, one per second
ut161e log --csv > log.csv    # CSV in SI base units
ut161e press range            # also: auto select hz hold rel minmax
                              #       minmax-off peak peak-off light
```

All take `--host` and `--port`. In the CSV, `9.9e+37` means overload and
`9.91e+37` no value. The dial can only be turned by hand, and the meter ignores
some buttons in some modes.

## SCPI

One or more commands per line, separated by `;`, over a raw TCP socket.

| Command | Meaning |
|---|---|
| `*IDN?` | identification |
| `READ?` `FETC?` `MEAS?` | value in SI base units; `9.9E+37` overload, `9.91E+37` no value |
| `UNIT?` | `"V"`, `"A"`, `"Ohm"`, `"F"`, `"Hz"`, `"%"` |
| `CONF?` | function and range mode, e.g. `"VOLT:DC AUTO"` |
| `SENS:RANG?` | full scale of the range; `9.91E+37` if the function has none |
| `SENS:RANG:AUTO?` | `1` auto, `0` manual |
| `SENS:RANG:STEP` `SENS:RANG:AUTO ON` | the RANGE and AUTO buttons |
| `SYST:FLAG?` | e.g. `"HOLD,REL"`: HOLD REL MAX MIN PEAK LOWBATT |
| `SYST:KEY <button>` | press a button (`MINMAX_OFF`, not `minmax-off`) |
| `SYST:ERR?` | the connection's next error |

```bash
printf 'READ?;UNIT?;CONF?\n' | nc localhost 5025
```

There is no authentication: whoever reaches the port can press the buttons.
Do not read the same cable with QtDMM at the same time.

## Development

```bash
nix develop
nix build
```

## Credits and licence

GPL-3.0-or-later. The meter protocol follows
[QtDMM](https://github.com/qtdmm/QtDMM).
