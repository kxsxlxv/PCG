@echo off
rem Build the Stage34 standalone Release app (no editor / MCPBridge).
rem 1) Copy AppWorldLogic.cpp next to this script into the UNIGINE project source/.
rem 2) Configure + build Release with CMake + VS2022 BuildTools.
setlocal
set PROJ=C:\Users\kisel\OneDrive\Документы\UNIGINE Projects\RealCityPCG
copy /Y "%~dp0AppWorldLogic.cpp" "%PROJ%\source\AppWorldLogic.cpp"
cmake -S "%PROJ%\source" -B "%PROJ%\build_sl" -G "Visual Studio 17 2022" -A x64
cmake --build "%PROJ%\build_sl" --config Release
echo Output: %PROJ%\bin\RealCityPCG_x64.exe
endlocal
