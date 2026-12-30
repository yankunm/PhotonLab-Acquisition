# PhotonLab Acquisition v0.3-dev

Scientific acquisition GUI for TOPTICA DLC pro and Thorlabs PM100D.

**Development preview — physical laboratory validation required.** Automated tests use simulated instruments and mocked driver calls only.

Download the [v0.3-dev release](https://github.com/yankunm/PhotonLab-Acquisition/releases/tag/v0.3-dev), extract into a new folder, run `Acquisition/setup.bat`, then `Acquisition/launch.bat`. Keep previous versions for rollback. Existing machine configuration is preserved.

See [installation and usage](Acquisition/README.md), [changelog](Acquisition/CHANGELOG.md), [hardware validation checklist](Acquisition/HARDWARE_VALIDATION.md), and [software validation](VALIDATION.md).

This preview adds read-only Monitor Only, provenance-gated historical integration, scientific convergence visualization, fresh-setting confirmation, finalized-measurement progress and whole-cycle ETA. Editable TOPTICA controls, saturation support and standalone executable packaging remain unfinished.

All screenshots below contain synthetic data and placeholder paths, not laboratory measurements.

![Synthetic acquisition view](screenshots/acquisition-simulated.png)
![Synthetic convergence view](screenshots/convergence-simulated.png)
![Synthetic monitor view](screenshots/monitor-simulated.png)
