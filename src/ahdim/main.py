from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from ahdim.controllers.app_controller import AppController
from ahdim.controllers.configuration_controller import ConfigurationController
from ahdim.services.hardware import HardwareService
from ahdim.views.configuration_window import ConfigurationWindow
from ahdim.views.main_window import MainWindow


def build_controller(config_path: str | Path | None = None) -> AppController:
    hardware = HardwareService(config_path=config_path)
    return AppController(hardware)


def build_configuration_controller(config_path: str | Path | None = None) -> ConfigurationController:
    hardware = HardwareService(config_path=config_path)
    return ConfigurationController(hardware, config_path=hardware.config_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HDIM detector-alignment console")
    parser.add_argument("--config", default=None, help="Optional path to device_roles.json")
    parser.add_argument("--configure", action="store_true", help="Open the system configuration window")
    parser.add_argument("--headless-scan", action="store_true", help="Run discovery only and print a text summary")
    args = parser.parse_args(argv)

    if args.headless_scan:
        controller = build_controller(args.config)
        controller.refresh()
        for device in controller.snapshot.devices:
            serial = f" [{device.serial}]" if device.serial else ""
            print(f"{device.status.value:7} {device.family.value:9} {device.display_name}{serial}")
        return 0

    app = QApplication(sys.argv)
    if args.configure:
        config_controller = build_configuration_controller(args.config)
        window = ConfigurationWindow(config_controller)
    else:
        controller = build_controller(args.config)
        window = MainWindow(controller)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
