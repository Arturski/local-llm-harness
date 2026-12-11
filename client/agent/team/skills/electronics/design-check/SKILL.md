---
name: design-check
description: Check each part of a circuit or bill of materials against its ratings with derating margins (power, voltage, current, temperature, GPIO limits, regulator dropout). Use before calling a design finished and whenever asked whether a part or circuit is safe, adequate or will overheat.
---

# Check a design against its limits

If the request states its own derating rule, that rule wins; otherwise use the limits below.

1. Write `stress.txt`, one line per check: `REF KIND ACTUAL RATED` (SI prefixes allowed), for example `R17 resistor_power 78m 125m`. ACTUAL is computed in code for the worst operating condition (highest supply, highest load, highest ambient). RATED is copied from the datasheet line, which you name.
2. Kinds and limits (`python3 scripts/derate.py list` prints them):
   - `resistor_power`: at most 50% of rated power (60% is the ceiling);
   - `cap_ceramic_v` (X5R, X7R) and `cap_tantalum_v`: at most 50% of rated voltage; `cap_c0g_v`, `cap_electrolytic_v`, `cap_polymer_v`: at most 80%;
   - `led_current`: at or below the rated continuous current, not the peak rating;
   - `gpio_current`: at or below the per-pin limit; add a second line with the sum of all pins against the chip's total limit;
   - `semi_voltage`, `semi_current` (diodes, transistors, MOSFETs, regulator output): at most 80% of the rating;
   - `junction_temp`: Tj = ambient + power × thermal resistance, at least 25 °C below the maximum;
   - `dropout`: ACTUAL = lowest input voltage minus output voltage, RATED = dropout voltage at the load current; ACTUAL must not be smaller.
3. Run `python3 scripts/derate.py bom stress.txt`. It prints the ratio, the limit and PASS or FAIL for every line and exits 1 if any line fails. One check alone: `derate.py check resistor_power 78m 125m`.
4. Checks the script cannot do. Answer each with yes, no or not applicable, and the datasheet line:
   - logic levels: the driver's output-high voltage reaches the receiver's input-high threshold, and no pin sees more than its own supply unless it is marked 5 V tolerant;
   - a MOSFET is fully on at the GPIO voltage (use the gate voltage at which its on-resistance is specified, not the threshold voltage);
   - relays, motors and solenoids have a flyback diode and are not driven directly from a GPIO;
   - every chip has a 100 nF capacitor at its supply pin; I2C lines have pull-ups; no input floats;
   - polarised capacitors and diodes face the right way; a fuse or reverse-polarity protection sits where a battery or external supply connects.
5. For each FAIL propose the smallest change (next power rating, higher voltage rating, larger resistor, heat sink), put the new value in `stress.txt` and run step 3 again.
6. Report a table: part, check, actual, rated, ratio, verdict. Write "not checked" for any rating you could not find; never assume one.
