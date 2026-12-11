# Electronics expert: evidence note

Date: 2026-12-11. Scope: the `electronics` profile for the 35B local model. **[paper]** is an arXiv paper with an evaluation, page opened; **[vendor]** is a manufacturer or agency guideline. "Excerpt" means I saw only the search-result excerpt (PDFs were not downloaded). *Inference* marks my own conclusions.

## What is known

**Language models are weak at circuit problems, most of all at topology and direction.**
- [CIRCUIT](https://arxiv.org/abs/2502.07980) [paper]: 510 analog-circuit questions. The best model, GPT-4o, got 48.04% of the final numbers right and passed 27.45% of the unit tests that group related questions; topology is named as the hard part.
- [Chen, Sun and Zhang](https://arxiv.org/abs/2512.10159) [paper]: Gemini 2.5 Pro solved 66 of 83 undergraduate circuit problems (79.52%). Of its 17 failures, 6 had a wrong source polarity, 5 an invented current direction, 5 a faulty analysis and 2 an invented connection. Having it write a netlist, simulating that with ngspice and retrying on a mismatch (plus better source detection) reached 81 of 83.
- *Inference*: a 35B local model will do worse than these frontier models, so the profile leans on tools, not recall.

**Moving arithmetic into code helps.** [Program of Thoughts](https://arxiv.org/abs/2211.12588) [paper]: writing a program and running it gave about 12% average gain over chain-of-thought on eight numerical datasets.

**Engineers derate, with numbers.**
- [NASA preferred practice PD-ED-1201](https://extapps.ksc.nasa.gov/Reliability/Documents/Preferred_Practices/1201.pdf) [vendor, excerpt]: typical limits of 60% of rated power for resistors, 60% of rated voltage for capacitors, 50% of rated power or 75% of rated voltage for semiconductors.
- [KEMET](https://www.kemet.com/content/dam/kemet/lightning/obsolete/technical-archive/2004-CARTS-Europe-Derating-Differences.pdf) [vendor, excerpt]: 50% voltage derating for MnO2 tantalum, use at 80 to 90% of rated voltage for polymer types. [Kyocera AVX](https://www.kyocera-avx.com/news/voltage-derating-rules-for-solid-tantalum-and-niobium-capacitors/) [vendor, excerpt]: 50% is a general rule that application knowledge can relax.
- [Analog Devices](https://www.analog.com/en/technical-articles/temperature-and-voltage-variation-ceramic-capacitor.html) [vendor, excerpt]: a 4.7 µF X7R part kept about a third of its capacitance at 12 V bias, so such ceramics need voltage headroom.
- [Texas Instruments SPRA953](https://www.ti.com/lit/SPRA953) [vendor, excerpt]: junction temperature = ambient + junction-to-ambient thermal resistance × power; the datasheet resistance holds only for the test board.

## How each element of the profile follows

| Element | Basis |
|---|---|
| Known values with units first; mind the prefixes | *Inference* from CIRCUIT's gap between single answers and unit tests |
| Compute in code; `ecalc.py` | Program of Thoughts |
| `circuit-solve` with `dcsolve.py`, compared with hand reasoning | Chen et al.: checking against a simulation removed most errors. The sandbox has no SPICE, so a DC nodal solver stands in (*inference* that this carries over) |
| Netlist format that says in words which way a current source pushes | The polarity and direction failures in Chen et al. |
| Standard E-series value, then compute again | Ordinary practice (*inference*) |
| `design-check` limits: resistor power 50% (ceiling 60%), capacitor voltage 50 or 80% by type, semiconductors 80%, junction 25 °C below maximum | NASA, KEMET and Analog Devices figures above. 50% for resistors, 80% for semiconductors and the 25 °C margin are my choices near those values, not quotations |
| Regulator dissipation and junction temperature rule | TI equation; that models mistake dropout for the voltage across the part is my expectation, tested by the `regulator` task |
| I2C pull-up range (0.8473 × bus capacitance) | TI application report SLVA689, cited from memory, not re-opened |
| Mains and injury clause | *Inference*: no benchmark here measures safety; a wrong answer is costly |

## Not known

I found no study of a model this size on electronics design tasks. Whether the skills help is what `bench/agents/suites/electronics.py` is meant to measure.
