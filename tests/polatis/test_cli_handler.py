import logging
from unittest.mock import Mock

from polatis.cli.polatis_cli_handler import PolatisCliHandler


def test_cli_session_logs_to_driver_log():
    # without a logger cli 6 logs to "cloudshell_cli", which no driver file handler sees
    handler = PolatisCliHandler()
    handler._cli = Mock()
    handler._session_types = ["TL1"]  # as in polatis_runtime_config.yml
    handler._ports = {"TL1": 3082}
    handler.define_session_attributes("10.0.0.1", "admin", "admin")

    handler.default_mode_service()

    args = handler._cli.get_session.call_args.args
    assert len(args) == 3, f"no logger passed to CLI.get_session: {args}"
    logger = args[2]
    assert isinstance(logger, logging.Logger)
    assert logger.name.startswith("cloudshell.")
