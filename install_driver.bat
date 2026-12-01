@ECHO OFF
setlocal

rem Builds the Python environment of the Polatis driver and creates polatis.exe next to the driver folder.
rem Everything is written to install_driver.log in this folder. See INSTALL.txt.
rem Optional argument: the full path of the python.exe to use instead of the one found automatically.

set "DRIVER_FOLDER=%~dp0"
if "%DRIVER_FOLDER:~-1%"=="\" set "DRIVER_FOLDER=%DRIVER_FOLDER:~0,-1%"
set "DRIVER_NAME=polatis"
set "LOG=%DRIVER_FOLDER%\install_driver.log"
set "QS_PYTHON_PATH=%DRIVER_FOLDER%\..\..\python"
set "QS_PYTHON=%~1"

>>"%LOG%" echo ----------------------------------------------------------------------
>>"%LOG%" echo install_driver.bat started %DATE% %TIME%
>>"%LOG%" echo Driver folder: %DRIVER_FOLDER%

if defined QS_PYTHON goto PYTHON_CHOSEN
if not exist "%QS_PYTHON_PATH%" goto SEARCH_PATH

>>"%LOG%" echo Python folders found in %QS_PYTHON_PATH%:
>>"%LOG%" dir /b /ad "%QS_PYTHON_PATH%"

rem CloudShell names the folder just "3" (Server\python\3), so match the leading digit only.
for /f "delims=" %%x in ('dir /b /ad "%QS_PYTHON_PATH%" 2^>nul ^| findstr /r /b "3"') do set "QS_PYTHON=%QS_PYTHON_PATH%\%%x\python.exe"
if defined QS_PYTHON goto PYTHON_CHOSEN

:SEARCH_PATH
>>"%LOG%" echo No Python 3 folder found in the CloudShell python folder, using python.exe from the PATH
set "QS_PYTHON=python.exe"

:PYTHON_CHOSEN
>>"%LOG%" echo Selected python: %QS_PYTHON%
echo Using Python: %QS_PYTHON%

"%QS_PYTHON%" --version >>"%LOG%" 2>&1
if not "%ERRORLEVEL%"=="0" goto PYTHON_FAILED

"%QS_PYTHON%" "%DRIVER_FOLDER%\install_driver.py"
set "INSTALL_EXIT=%ERRORLEVEL%"
if not "%INSTALL_EXIT%"=="0" goto INSTALL_FAILED

copy /y "%DRIVER_FOLDER%\driver_exe_template" "%DRIVER_FOLDER%\..\%DRIVER_NAME%.exe" >>"%LOG%" 2>&1
if not "%ERRORLEVEL%"=="0" goto COPY_FAILED

>>"%LOG%" echo Created %DRIVER_FOLDER%\..\%DRIVER_NAME%.exe
>>"%LOG%" echo install_driver.bat finished successfully %DATE% %TIME%
echo.
echo Installation finished successfully. The driver executable was created.
echo Log file: %LOG%
exit /b 0

:PYTHON_FAILED
>>"%LOG%" echo ERROR: "%QS_PYTHON%" could not be run. Nothing was installed and %DRIVER_NAME%.exe was NOT created.
echo.
echo ERROR: "%QS_PYTHON%" could not be run. Nothing was installed.
echo Run this file again with the full path of a Python 3 python.exe as its argument.
echo Log file: %LOG%
exit /b 1

:INSTALL_FAILED
>>"%LOG%" echo ERROR: the environment could not be built, exit code %INSTALL_EXIT%. %DRIVER_NAME%.exe was NOT created.
echo.
echo ERROR: the driver environment could not be built, so %DRIVER_NAME%.exe was NOT created.
echo Send the log file to support: %LOG%
exit /b 1

:COPY_FAILED
>>"%LOG%" echo ERROR: %DRIVER_NAME%.exe could not be copied. It is probably in use by a running driver.
echo.
echo ERROR: %DRIVER_NAME%.exe could not be created. Stop the running driver and run this file again.
echo Log file: %LOG%
exit /b 1
