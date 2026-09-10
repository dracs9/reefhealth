# Calibration — turning device-relative numbers into physical ones

Until this procedure is done, the station is **uncalibrated**, and it says so:

* every recording is stored with `calibrated = 0` and `spl_db_re_1upa = NULL`;
* every playback session is stored with `calibrated = 0` and `spl_db = NULL`;
* levels reported anywhere are **dBFS** — digital full-scale, meaningful only
  relative to *this* hydrophone at *this* gain setting.

That is the correct state to be in when the constants are unknown. Do not fill
the config with plausible-looking numbers to make the columns populate: a
fabricated sensitivity produces confident dB re 1 µPa figures that are wrong,
and nothing downstream can tell that they are wrong.

---

## 1. What is and is not affected by calibration

| Quantity | Survives a gain change? | Needs calibration? |
|---|---|---|
| `boat_noise_fraction` | Yes — band-power **ratio** | No, but see §4 |
| `biophony_fraction`, `acoustic_richness` | Yes — ratios/diversity | No |
| Absolute level ("SPL") | **No** | Yes |
| Cross-device / cross-deployment comparison | **No** | Yes |
| `PlaybackCaps.max_volume` as an *acoustic* limit | **No** | Yes |

The health model reads embeddings and index *ratios*, so it is not blocked on
calibration. What is blocked: reporting sound pressure, comparing levels between
devices or sites, and capping emitted loudness in physical units.

---

## 2. Capture chain (hydrophone → dB re 1 µPa)

Three constants, all on `hardware.hydrophone` in the station YAML:

| Key | Meaning | Where it comes from |
|---|---|---|
| `sensitivity_db_re_1v_per_upa` | Hydrophone sensitivity **M**, a negative number (e.g. `-180.0`) | Datasheet or calibration certificate |
| `system_gain_db` | Analog preamp gain ahead of the ADC | Preamp setting; measure it, don't assume the dial |
| `full_scale_v` | ADC full-scale input, in volts **peak** | Interface datasheet, or measure §2.2 |

The conversion (`reef_ai/hardware/calibration.py`):

```
SPL = dBFS + 20·log10(full_scale_v) − system_gain_db − M
```

### 2.1 Preferred: use a calibrator
With a pistonphone or hydrophone calibrator emitting a known level `L_ref`
(e.g. 250 Hz at 146 dB re 1 µPa):

1. Fit the calibrator, set the operating preamp gain.
2. `python scripts/hardware_selftest.py --config configs/station_pi.yaml` and
   read the reported **rms dBFS**.
3. Solve for the combined constant:
   `20·log10(full_scale_v) − system_gain_db − M = L_ref − dBFS_measured`.
4. Record it as `sensitivity_db_re_1v_per_upa` with `full_scale_v: 1.0` and
   `system_gain_db: 0.0`, and note in `site_name`/deployment notes that it is a
   *system* calibration, not a bare hydrophone sensitivity.

This is the only method that captures the whole chain, including cable losses
and the USB interface's actual input range.

### 2.2 Fallback: datasheet + measured full scale
No calibrator:

1. Take **M** from the hydrophone datasheet.
2. Set the preamp to a fixed, marked position and record `system_gain_db`.
3. Determine `full_scale_v`: feed a known sine (signal generator, measured with
   a multimeter/scope in V RMS) into the interface at the same gain, capture it,
   and compute `full_scale_v = V_peak / 10^(peak_dBFS/20)`.

Treat the result as approximate — datasheet sensitivity is typically ±3 dB and
frequency-dependent.

### 2.3 Never change gain silently
The constants are persisted **on every recording row**
(`sensitivity_db_re_1v_per_upa`, `system_gain_db`, `full_scale_v`, `gain_db`),
so old data stays interpretable after a hardware change. That only works if the
config is updated at the same time as the hardware. Changing the preamp dial
without updating `system_gain_db` silently corrupts every subsequent absolute
level, and the database will not be able to tell you it happened.

---

## 3. Projector chain (digital gain → emitted SPL)

Two constants on `hardware.speaker`, plus one cap on `playback`:

| Key | Meaning |
|---|---|
| `calibration_gain` | The digital gain used for the reference measurement |
| `calibration_spl_db_at_1m` | The SPL measured at 1 m at that gain |
| `playback.max_spl_db` | The safety cap you actually want to enforce |

Procedure:

1. In a tank or open water, place a **calibrated** reference hydrophone 1 m from
   the projector, on-axis.
2. Play a reference file at a known gain — pick one near the intended operating
   level, not at full scale, because the linearity assumption below is only
   good near the measurement point.
3. Record the measured SPL as `calibration_spl_db_at_1m` and the gain used as
   `calibration_gain`.
4. Set `playback.max_spl_db` to the limit your permit/ethics approval allows.

The controller then converts the cap to a digital gain:

```
gain = calibration_gain · 10^((max_spl_db − calibration_spl_db_at_1m)/20)
```

and clamps to it, never above 1.0. **Until step 3 is done,
`playback.max_spl_db` is not enforced at all** — `max_volume` caps a digital
gain, which is not a sound-pressure limit, and the session row records
`calibrated = 0` to say so.

Re-measure after any change to the amplifier, the transducer, the enclosure, or
the supply voltage.

---

## 4. Re-tuning the decision thresholds

`DecisionThresholds.boat_noise_max = 0.35` (`reef_ai/config.py`) was tuned on
the Indonesian dataset recordings, **not** on this hydrophone. It is a band-power
ratio, so it is not disturbed by a gain change — but it does depend on the
device's frequency response, and a hydrophone with a different low-frequency
roll-off will put the boat-noise band at a different fraction of total energy.

Before trusting it in the field:

1. Collect captures at the deployment site across a boat-traffic gradient.
2. Compute `boat_noise_fraction` for each and compare against listening notes.
3. Set the threshold from the observed distribution at the site.

Do not carry the 0.35 over as if it had been validated on this device.

---

## 5. Checking the current state

```bash
python scripts/hardware_selftest.py --config configs/station_pi.yaml
```

reports calibrated/uncalibrated for both chains in section 1, and the measured
capture level in section 3. In the database:

```sql
SELECT id, device, calibrated, rms_dbfs, spl_db_re_1upa,
       sensitivity_db_re_1v_per_upa, system_gain_db, full_scale_v
FROM recordings ORDER BY id DESC LIMIT 5;

SELECT id, volume, calibrated, spl_db, measured FROM playback_sessions
ORDER BY id DESC LIMIT 5;
```

`calibrated = 0` with a NULL SPL is the honest uncalibrated state, not a bug.
