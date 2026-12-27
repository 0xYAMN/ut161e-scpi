import unittest

from ut161e_scpi import bridge, client


def frame(code, text, rng=0, flags_b=0, flags_c=0):
    body = bytearray(b"\xab\xcd\x10")
    body += bytes([code, 0x30 + rng]) + text.rjust(7).encode()
    body += bytes([0, 0, 0, flags_b, flags_c])
    return bytes(body + sum(body).to_bytes(2, "big"))


class Decode(unittest.TestCase):
    def test_dc_volts(self):
        self.assertEqual(bridge.decode(frame(2, "8.4110")), (8.411, "V", "VOLT:DC AUTO 2.2 V"))

    def test_prefix_and_manual_range(self):
        value, unit, conf = bridge.decode(frame(6, "4.700", rng=1, flags_b=0x04))
        self.assertAlmostEqual(value, 4700)
        self.assertEqual((unit, conf), ("Ohm", "RES MAN 2.2 kOhm"))

    def test_range(self):
        self.assertEqual(bridge.decode(frame(2, "8.411", rng=1))[2], "VOLT:DC AUTO 22 V")
        self.assertEqual(bridge.decode(frame(18, "120"))[2], "HFE AUTO")

    def test_overload(self):
        self.assertEqual(bridge.decode(frame(6, "O.L"))[0], bridge.OVERLOAD)

    def test_no_number(self):
        self.assertEqual(bridge.decode(frame(20, "EF"))[0], bridge.NO_VALUE)


class Framing(unittest.TestCase):
    def test_skips_noise_and_bad_checksum(self):
        good = frame(2, "1.0000")
        bad = good[:-1] + bytes([good[-1] ^ 1])
        buf = bytearray(b"xx" + bad + good)
        self.assertEqual(bridge.take_frame(buf), good)
        self.assertEqual(buf, b"")

    def test_incomplete(self):
        self.assertIsNone(bridge.take_frame(bytearray(frame(2, "1.0000")[:10])))


class Scpi(unittest.TestCase):
    def test_compound_query(self):
        latest = bridge.Latest()
        latest.set((8.411, "V", "VOLT:DC AUTO"))
        self.assertEqual(
            bridge.answer("READ?;UNIT?;:conf?\n", latest),
            '+8.411000E+00;"V";"VOLT:DC AUTO"',
        )

    def test_nothing_received(self):
        self.assertEqual(bridge.answer("READ?", bridge.Latest()), "+9.910000E+37")

    def test_unknown_command(self):
        self.assertIsNone(bridge.answer("*RST", bridge.Latest()))


class Buttons(unittest.TestCase):
    def test_frame(self):
        self.assertEqual(bridge.key_frame("RANGE"), bytes.fromhex("abcd034601c1"))

    def test_press(self):
        pressed, errors = [], []
        reply = bridge.answer(
            "SYST:KEY hold;:SENS:RANG:AUTO ON;:SYST:ERR?",
            bridge.Latest(),
            pressed.append,
            errors,
        )
        self.assertEqual(pressed, ["HOLD", "AUTO"])
        self.assertEqual(reply, bridge.NO_ERROR)

    def test_unknown_button(self):
        pressed = []
        reply = bridge.answer("SYST:KEY OFF;:SYST:ERR?", bridge.Latest(), pressed.append)
        self.assertEqual((pressed, reply), ([], '-100,"Command error"'))


class Format(unittest.TestCase):
    def test_reading(self):
        self.assertEqual(client.format_reading(8.411, "V"), "8.4110 V")
        self.assertEqual(client.format_reading(4700, "Ohm"), "4.7000 kΩ")
        self.assertEqual(client.format_reading(9.9e37, "Ohm"), "OL")
        self.assertEqual(client.format_reading(9.91e37, "V"), "----")


if __name__ == "__main__":
    unittest.main()
