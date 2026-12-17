@echo off
setlocal
pushd "%~dp0" || exit /b 1
where py >nul 2>&1
if not errorlevel 1 (
    py -3 start.py
) else (
    where python >nul 2>&1
    if errorlevel 1 (
        echo Instale o Python 3.9 ou mais recente para abrir o Reels Lab.
        goto :failure
    )
    python start.py
)
if errorlevel 1 goto :failure
popd
exit /b 0

:failure
pause
popd
exit /b 1
