@echo off
echo ====================================
echo  RESET ATTENDAI
echo ====================================
echo.
echo This will DELETE:
echo  - All registered faces
echo  - Trained model
echo  - Attendance records
echo  - Database
echo.
set /p confirm="Are you sure? (yes/no): "
if /i not "%confirm%"=="yes" exit

echo.
echo Removing data...

del attendance.db 2>nul
del attendance.db-shm 2>nul
del attendance.db-wal 2>nul
del attendance.csv 2>nul
del /s /q dataset\*.* 2>nul
del /s /q trainer\*.* 2>nul
del /s /q known_faces\*.* 2>nul
del /s /q attendance_logs\*.* 2>nul
del /s /q captured_alerts\*.* 2>nul
del /s /q reports\*.* 2>nul
del /s /q logs\*.* 2>nul

rmdir /s /q dataset 2>nul
rmdir /s /q trainer 2>nul
rmdir /s /q known_faces 2>nul
rmdir /s /q attendance_logs 2>nul
rmdir /s /q captured_alerts 2>nul
rmdir /s /q reports 2>nul
rmdir /s /q logs 2>nul

mkdir dataset
mkdir trainer
mkdir known_faces
mkdir attendance_logs
mkdir captured_alerts
mkdir reports
mkdir logs

echo.
echo ====================================
echo  ALL DATA REMOVED!
echo ====================================
echo.
echo You can now start fresh.
pause
