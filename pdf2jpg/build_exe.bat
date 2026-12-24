@echo off
REM PDF -> JPG 변환기 단일 exe 빌드 스크립트
REM 결과물: dist\pdf2jpg.exe (오프라인 PC에서 Python 없이 실행 가능)

setlocal
cd /d "%~dp0"

echo === PyInstaller 설치 확인/설치 ===
python -m pip install --upgrade pip >nul
python -m pip install pyinstaller || goto :error

echo === 빌드 시작 (첫 실행시는 1~2분 소요) ===
python -m PyInstaller --onefile --windowed --name pdf2jpg pdf2jpg_gui.py || goto :error

if exist "dist\pdf2jpg.exe" (
    echo.
    echo === 빌드 완료 ===
    echo 결과물: %CD%\dist\pdf2jpg.exe
    echo 오프라인 PC에 이 파일만 복사하세요.
) else (
    echo 빌드 결과를 찾을 수 없습니다.
    goto :error
)

pause
exit /b 0

:error
echo.
echo 오류가 발생했습니다. 위 메시지를 확인하세요.
pause
exit /b 1
