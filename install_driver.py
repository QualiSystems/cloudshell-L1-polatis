"""Builds the Python environment of the Polatis layer one driver.

Started by install_driver.bat with the Python that CloudShell provides. Every step is written to
install_driver.log in the driver folder, together with the full output of every command it runs.
Exit code 0 means the environment was built and verified, anything else means it was not.
"""
import logging
import os
import platform
import shutil
import struct
import subprocess
import sys

DRIVER_FOLDER = os.path.dirname(os.path.abspath(__file__))
PACKAGES_FOLDER = os.path.join(DRIVER_FOLDER, "packages")
REQUIREMENTS_FILE = os.path.join(DRIVER_FOLDER, "requirements.txt")
LOG_FILE = os.path.join(DRIVER_FOLDER, "install_driver.log")

EXPECTED_FOLDER_NAME = "cloudshell-L1-polatis"
SUPPORTED_PYTHONS = [(3, 9), (3, 13)]  # the packages folder has wheels for these
ENVIRONMENT_ENTRIES = ["Include", "Lib", "Scripts", "Tcl", "pyvenv.cfg"]

VERIFY_IMPORTS = [
    "cloudshell.layer_one.core.command_executor",
    "cloudshell.layer_one.core.driver_listener",
    "cloudshell.layer_one.core.helper.runtime_configuration",
    "cloudshell.layer_one.core.helper.xml_logger",
    "cloudshell.logging.qs_logger",
    "cloudshell.cli.session.session_exceptions",
    "paramiko",
    "yaml",
    "cryptography",
    "polatis.driver_commands",
]

logger = logging.getLogger("install_driver")


def configure_logging():
    logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    file_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)


def as_ascii(text):
    """Keeps console encodings from failing on unusual characters in command output."""
    return text.encode("ascii", "replace").decode("ascii")


def run_command(arguments, working_folder=None):
    """Runs a command, logs it and all its output, and returns its exit code (-1 if it could not start)."""
    logger.info("Running: %s", " ".join('"{}"'.format(argument) if " " in argument else argument
                                        for argument in arguments))
    try:
        completed = subprocess.run(arguments, cwd=working_folder, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, universal_newlines=True, errors="replace")
    except OSError as error:
        logger.error("The command could not be started: %s", error)
        return -1
    for line in completed.stdout.splitlines():
        logger.debug("    %s", as_ascii(line))
    logger.info("Exit code: %s", completed.returncode)
    return completed.returncode


def environment_python():
    if os.name == "nt":
        return os.path.join(DRIVER_FOLDER, "Scripts", "python.exe")
    return os.path.join(DRIVER_FOLDER, "bin", "python")


def describe_system():
    logger.info("Driver folder: %s", DRIVER_FOLDER)
    logger.info("Operating system: %s", platform.platform())
    logger.info("Python: %s (%s-bit) at %s", platform.python_version(),
                struct.calcsize("P") * 8, sys.executable)

    if sys.version_info[:2] not in SUPPORTED_PYTHONS:
        logger.warning("This package bundles wheels for Python %s only, but %s is running this script. "
                       "Compiled packages (cffi, cryptography, PyYAML) will most likely fail to install.",
                       " and ".join("%d.%d" % v for v in SUPPORTED_PYTHONS), platform.python_version())

    folder_name = os.path.basename(DRIVER_FOLDER)
    if folder_name != EXPECTED_FOLDER_NAME:
        logger.warning("The driver folder is named '%s'. The driver executable looks for a folder named '%s' "
                       "next to it, so the agent will not start unless the folder is renamed.",
                       folder_name, EXPECTED_FOLDER_NAME)

    if os.path.isdir(PACKAGES_FOLDER):
        wheels = sorted(os.listdir(PACKAGES_FOLDER))
        logger.info("Offline packages folder: %d file(s)", len(wheels))
        for wheel in wheels:
            logger.debug("    %s", wheel)
    else:
        logger.warning("There is no packages folder, packages will be downloaded from the internet.")


def remove_old_environment():
    for entry in ENVIRONMENT_ENTRIES:
        path = os.path.join(DRIVER_FOLDER, entry)
        if not os.path.exists(path):
            continue
        logger.info("Removing the previous environment entry %s", path)
        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except OSError as error:
            logger.error("Could not remove %s: %s. Stop the polatis driver process (or the execution server) "
                         "that is using it and run the installation again.", path, error)
            return False
    return True


def create_environment():
    """Creates the virtual environment in the driver folder. Returns True when its python exists."""
    virtualenv_command = [sys.executable, "-m", "virtualenv"]
    if os.path.isdir(PACKAGES_FOLDER):
        virtualenv_command += ["--extra-search-dir", PACKAGES_FOLDER]
    attempts = [
        {"tool": "venv", "command": [sys.executable, "-m", "venv", DRIVER_FOLDER]},
        {"tool": "virtualenv", "command": virtualenv_command + [DRIVER_FOLDER]},
    ]

    for attempt in attempts:
        logger.info("Creating the virtual environment with %s", attempt["tool"])
        run_command(attempt["command"])
        if os.path.exists(environment_python()):
            logger.info("The virtual environment python exists: %s", environment_python())
            return True
        logger.warning("%s did not create %s", attempt["tool"], environment_python())

    logger.error("The virtual environment could not be created. The Python at %s needs either the standard "
                 "'venv' module (with ensurepip) or the 'virtualenv' package. See the output above.",
                 sys.executable)
    return False


def pip_command(*arguments):
    return [environment_python(), "-m", "pip"] + list(arguments)


def offline_options():
    if os.path.isdir(PACKAGES_FOLDER):
        return ["--no-index", "--find-links", PACKAGES_FOLDER]
    return []


def upgrade_pip():
    """Best effort, the pip that comes with the environment is good enough when this fails."""
    logger.info("Upgrading pip from the offline packages")
    exit_code = run_command(pip_command("install", "--upgrade", *offline_options(), "pip"))
    if exit_code != 0:
        logger.warning("pip could not be upgraded, continuing with the bundled version")
    return True


def install_requirements():
    logger.info("Installing the driver requirements from %s", REQUIREMENTS_FILE)
    exit_code = run_command(pip_command("install", *offline_options(), "-r", REQUIREMENTS_FILE))
    if exit_code == 0:
        return True

    logger.error("The requirements could not be installed. Details that help to find the reason follow.")
    logger.info("Wheel tags this Python accepts (a wheel in the packages folder must match one of them):")
    run_command(pip_command("debug", "--verbose"))
    return False


def log_installed_packages():
    logger.info("Packages installed in the environment:")
    run_command(pip_command("list"))
    return True


def verify_environment():
    logger.info("Verifying that the driver and its dependencies can be imported")
    statements = "; ".join("import {}".format(module) for module in VERIFY_IMPORTS)
    exit_code = run_command([environment_python(), "-c", statements + "; print('all imports succeeded')"],
                            working_folder=DRIVER_FOLDER)
    if exit_code != 0:
        logger.error("An import failed, see the traceback above.")
        return False
    return True


def main():
    configure_logging()
    logger.info("-" * 70)
    logger.info("install_driver.py started")
    describe_system()

    steps = [
        {"description": "Remove the previous environment", "action": remove_old_environment},
        {"description": "Create the virtual environment", "action": create_environment},
        {"description": "Upgrade pip", "action": upgrade_pip},
        {"description": "Install the requirements", "action": install_requirements},
        {"description": "List the installed packages", "action": log_installed_packages},
        {"description": "Verify the environment", "action": verify_environment},
    ]
    for number, step in enumerate(steps, start=1):
        logger.info("STEP %d of %d: %s", number, len(steps), step["description"])
        if not step["action"]():
            logger.error("FAILED at step %d (%s). The driver is NOT ready. Log file: %s",
                         number, step["description"], LOG_FILE)
            return 1

    logger.info("SUCCESS: the driver environment is ready. Log file: %s", LOG_FILE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
