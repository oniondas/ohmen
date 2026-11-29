# Ohmen (team VoltStream, CFG-WVMG)

**Sees a battery's death coming.** A real-time EV pack health pipeline on [Condense](https://www.condense.io), built for Configure 2026.

**In one line:** a plain BMS rule waits for the pack to hit 55°C. Ohmen tracks each pack's resistance against *its own* healthy baseline, in the stream, and warns minutes earlier: **17 min 59 s earlier** in the recorded race, a **median of 7.4 min earlier** across 20 simulated faults, with **0 false alarms** on 20 healthy packs.

**Payoff:** about ₹3.5 of compute per 1,000 vehicles per day, which is ≈ ₹0.11 per scooter per month, with 0 AI model calls. That is a tiny fraction of the cost of one stranded delivery or one pack replacement.

[![Watch the Ohmen demo on YouTube](https://img.youtube.com/vi/BvL5PNqr2nY/hqdefault.jpg)](https://youtu.be/BvL5PNqr2nY)

**Watch the demo (2:14):** [youtu.be/BvL5PNqr2nY](https://youtu.be/BvL5PNqr2nY). A copy of an earlier cut is in the repo at [docs/Ohmen_demo.mp4](docs/Ohmen_demo.mp4).

| More to watch and read | Link |
|---|---|
| Recorded console replay: the live race on the stream (2:52, no audio) | [docs/ohmen_console_race.mp4](docs/ohmen_console_race.mp4) |
| Real-data check on NASA cells | [docs/REAL_DATA.md](docs/REAL_DATA.md) |
| Benchmark output | [docs/bench.txt](docs/bench.txt) |

## At a glance

```mermaid
flowchart LR
    P["ohmen-pulse<br/>input connector<br/>fleet BMS frames, 1 Hz"] --> T(["voltstream_.telemetry"])
    T --> C["ohmen-core<br/>custom transform<br/>live circuit model per pack"]
    T --> B["ohmen-threshold<br/>custom transform<br/>plain 55°C rule"]
    C --> H(["voltstream_.health"])
    C --> A(["voltstream_.alerts<br/>rider message, EN + HI"])
    C --> M(["voltstream_.metrics"])
    B --> BL(["voltstream_.baseline"])
    H --> D["console<br/>the race, side by side"]
    A --> D
    BL --> D
```

Both judges read the same topic. Ohmen warns on rising resistance; the plain rule waits for 55°C.

| Result | Value | Where it comes from |
|---|---|---|
| Lead over the 55°C alarm, recorded race | **17 min 59 s** | [console replay](docs/ohmen_console_race.mp4) |
| Faulty packs caught | **20 of 20** | `python tests/bench.py`, [docs/bench.txt](docs/bench.txt) |
| Median lead over the 55°C alarm | **7.4 min** | same bench |
| False alarms on 20 healthy packs | **0** | same bench |
| Tracking of the lab resistance read, NASA cells | **r = 0.93 to 0.98** | [docs/REAL_DATA.md](docs/REAL_DATA.md) |
| Compute cost | **≈ ₹3.5 per 1,000 vehicles per day** | measured in the transform |

**Architecture on Condense**

![architecture](docs/architecture.png)

**The console during the race**

![console](docs/console.png)

**Real data: Ohmen's in-stream resistance against NASA lab measurements**

![NASA replay](docs/nasa_replay.png)

## The problem

Delivery e-scooter fleets in Indian cities run packs hard in 35°C+ heat. A loosening busbar or a degrading cell interconnect adds resistance, and the extra resistance turns into heat. Today the BMS notices only when the pack crosses a temperature limit (say 55°C). By then the scooter is stranded mid-delivery, or worse, the pack is on its way to a thermal event.

**User:** the fleet operations desk, and the rider who gets the warning.
**Why real time:** the useful window is minutes. A nightly batch report finds the fault after the damage is done.

## What Ohmen does

Ohmen fits a small physics model of every pack, live, inside the stream:

1. **In-stream model fit.** A recursive least squares fit of a 1-RC Thevenin equivalent circuit runs on every BMS frame (pack V, I, T, SoC at 1 Hz). It tracks the pack's ohmic resistance R0, polarisation resistance R1 and time constant τ.
2. **Each pack against its own normal.** R0 is normalised to 25°C, so a warm pack isn't mistaken for a healthy one. Each vehicle learns its own baseline in its first ~5 minutes, so fleet-wide spread in cell ageing doesn't cause false alarms.
3. **Thermal forecast.** Combined with the pack's thermal datasheet values, the fitted R0 and the recent current load predict where the temperature is heading, and **how many minutes remain before the 55°C cut-off**.
4. **Driver alert.** When the status changes (OK → WATCH → ALERT), Ohmen sends the rider a fixed English or Hindi message built from a template.

The demo races Ohmen against the plain rule (`pack_t ≥ 55`), which runs as a second Condense transform (`ohmen-threshold`, the same image in its plain threshold mode) on the same topic. On the offline bench (`python tests/bench.py`: 20 faulty and 20 healthy simulated packs, 50 sim minutes each), Ohmen warned on **all 20 faulty packs, 1.6 to 2.8 minutes after the fault started**. That was a **median of 7.4 minutes before the 55°C alarm** (2.2 minutes at worst). It raised **0 false alarms** on the 20 healthy packs. Three faulty packs never reached 55°C at all, so the threshold never fired for them, while Ohmen still flagged them.

**Cost per use:** about 36 µs of CPU per message and **0 LLM calls**. That works out to roughly **₹3.5 per 1,000 vehicles per day**, assuming ₹4 per vCPU-hour. The console shows this figure live, measured inside the transform.

## How Condense is used

| Condense piece | Ohmen component | Topic(s) |
|---|---|---|
| Custom **input connector** (Applications, built from this repo) | `ohmen-pulse`: fleet simulator, 8 e-scooters, CAN/BMS-style frames | → `voltstream_.telemetry`, `voltstream_.truth`; ← `voltstream_.control` |
| Custom **transform** (Applications, built from this repo) | `ohmen-core`: RLS model fit, baseline, thermal ETA, alerts | `voltstream_.telemetry` → `voltstream_.health`, `voltstream_.alerts`, `voltstream_.metrics` |
| Custom **transform** `ohmen-threshold` (same image, `OHMEN_ROLE=baseline`) | the old way: `pack_t ≥ 55` | `voltstream_.telemetry` → `voltstream_.baseline` |
| Managed Kafka (shared cluster, team prefix ACL) | all topics above | |
| Pipeline canvas | auto-drawn from matching topics | |

The console (`ohmen-dash`) only reads the output topics and writes sandbox commands to `.control`. Per the rules, it can run anywhere.

## Run it on Condense

One Docker image serves every app. `OHMEN_ROLE` picks which one runs.

1. In the Kafka portal, create the topics `voltstream_.telemetry`, `.truth`, `.control`, `.health`, `.alerts`, `.metrics` and `.baseline`. The apps also try to create them on start.
2. Go to **Applications → Create Application** (Python), name it `ohmen-core`, and put this repo's `Dockerfile`, `requirements.txt` and `ohmen/` in its workspace (or connect this repo). Publish it as a **Transform**. Condense's build sandbox can't reach PyPI, so the Dockerfile falls back to Debian's `python3-confluent-kafka` package.
3. Do the same for `ohmen-pulse`, published as an **Input Connector**.
4. **Connectors → Custom → ohmen-pulse**, with ENVs `OHMEN_ROLE=pulse`, `OHMEN_PREFIX=voltstream_`, `OHMEN_SIM_SPEED=5` and the Kafka ENVs below. Deploy.
5. **Pipeline → Add Transform → Custom → ohmen-core**, with ENVs `OHMEN_ROLE=core`, `OHMEN_PREFIX=voltstream_` and the Kafka ENVs. Deploy.
6. **Pipeline → Add → Transform → ohmen-core** a second time, titled `ohmen-threshold`, with `OHMEN_ROLE=baseline`. It applies the plain `pack_t >= 55` rule to the same topic. (This Condense version's library has no prebuilt Alert Utility.)
7. Run the console anywhere: `OHMEN_ROLE=dash python -m ohmen`, with the Kafka ENVs set.

### Configuration (no secret values here)

| Variable | Meaning | Default |
|---|---|---|
| `OHMEN_ROLE` | `pulse`, `core`, `baseline` or `dash` | `core` |
| `OHMEN_PREFIX` | team topic prefix | `ohmen` |
| `OHMEN_TOPIC_<KIND>` | override any topic name | `<prefix>.<kind>` |
| `KAFKA_BOOTSTRAP_SERVERS` | broker list | `localhost:9092` |
| `KAFKA_SASL_USERNAME` / `KAFKA_SASL_PASSWORD` | Kafka portal credentials (set as masked ENVs) | none |
| `KAFKA_SECURITY_PROTOCOL` / `KAFKA_SASL_MECHANISM` | broker auth | `SASL_SSL` / `SCRAM-SHA-512` when credentials are set |
| `OHMEN_VEHICLES` | simulated fleet size | `8` |
| `OHMEN_SIM_SPEED` | simulated seconds per real second | `1` |
| `OHMEN_AUTO_FAULT` | scripted fault, e.g. `WB07-E103@360` (sim seconds) | none |
| `OHMEN_T_LIMIT` / `OHMEN_T_AMBIENT` | cut-off and ambient, °C | `55` / `34` |
| `PORT` | console port | `8080` |

## Reproduce the demo on a laptop

```bash
pip install -r requirements.txt
# any Kafka on localhost:9092, e.g. the Apache Kafka 3.8 tarball in KRaft mode
export OHMEN_PREFIX=voltstream_
python -m ohmen dash &        # http://localhost:8080
python -m ohmen core &
python -m ohmen baseline &    # the plain 55°C rule; on Condense it is the ohmen-threshold deploy
OHMEN_SIM_SPEED=10 OHMEN_AUTO_FAULT="WB07-E103@360" python -m ohmen pulse
python tests/test_observer.py
```

At any time, click **Inject loose busbar** in the console to fault the focused scooter.

## The data generator

`ohmen/physics.py` holds the simulator's ground truth. It models a 14S NMC 30 Ah pack as a 1-RC Thevenin circuit, with temperature-dependent R0, a lumped thermal model (3000 J/K, 5 W/K, 34°C ambient) and a stop-and-go delivery drive cycle with regen. Sensor noise is added at the BMS level (20 mV, 0.2 A, 0.1°C). The fault is a resistance that ramps up by 160 mΩ over 4 minutes. The true resistance is published on `.truth` only so the console can show how close the estimate is. The model never reads it.

## Limitations (honest)

- **The live demo data is simulated.** No real vehicle data was available, and the simulator and the observer share the same model structure, which flatters the fit. To check the estimator on real data, `tools/replay_nasa.py` replays 11.4 M real samples from four NASA random-walk 18650 cells: Ohmen's R0 tracks an independent step read with r 0.93-0.98 and capacity fade with r −0.90 to −0.95, and a slow SERVICE line (`ohmen/ageing.py`, R0 +10% over the pack's own first periods) flags 3 of 4 cells before 80% capacity (in-sample). See [docs/REAL_DATA.md](docs/REAL_DATA.md).
- Thermal parameters (`h`, `Cth`) and ambient temperature are fleet config, not learned per pack.
- Pack-level only. A per-cell version would localise the weak cell or joint.
- 1 Hz telemetry. Faster sampling would let the fit separate R0 from R1 better.
- The baseline is learned once per pack per session. A real deployment would store it per pack ID.

## Declarations

- **Built during the window:** all backend and pipeline code was written on 28 and 29 Nov 2026. No prebuilt backend was used.
- **Reused code and assets:** none from earlier projects. Libraries: `confluent-kafka` (Apache-2.0). Fonts: IBM Plex Sans and IBM Plex Mono via Google Fonts (SIL OFL). Base image: `python:3.12-slim`.
- **AI tools:** Claude (Anthropic) was used as a coding, design and writing assistant. It drafted the simulator, observer, console, tests, diagram and this README. The author reviewed the design, and every number in this README is checked by `tests/test_observer.py` and `tests/bench.py` (output in `docs/bench.txt`) against the simulator's hidden ground truth. The demo video's narration was generated with Google Gemini TTS (gemini-3.1-flash-tts-preview); its animation, music and sound effects are drawn and synthesised in code.
- **Outside help:** none.
- **Data:** synthetic only. No personal data, and no real vehicles are read or controlled.

## License

MIT, see [LICENSE](LICENSE).
