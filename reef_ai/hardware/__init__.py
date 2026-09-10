"""Hardware abstraction: device Protocols + mock and real drivers.

Every driver implements the Protocols in ``interfaces.py``, so the orchestration
layer never changes when hardware does. Drivers are selected from config by
``registry.py``, which refuses to silently substitute a mock under a real
hardware profile.

  interfaces.py     Hydrophone / Speaker / SensorArray Protocols, EnvReading,
                    CaptureMeta, PlaybackHandle
  registry.py       config -> concrete drivers
  calibration.py    dBFS <-> dB re 1 uPa, SPL cap -> digital gain
  errors.py         HardwareError
  mock.py           simulation drivers (MockHydrophone/Speaker/SensorArray)
  local_speaker.py  SoundDeviceSpeaker base + LaptopSpeaker (dev preview)
  usb_hydrophone.py UsbHydrophone — real USB capture
  pi_speaker.py     I2SSpeaker — MAX98357A projector with a GPIO mute line
  pi_sensors.py     PiSensorArray — DS18B20 over 1-Wire
"""
