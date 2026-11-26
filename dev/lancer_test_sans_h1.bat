@echo off
rem Essai A/B de la phase 7 (H1) : meme chose que lancer_test.bat (D:\PodoGest_donnees\test), mais avec les barres de
rem defilement d'origine (mises a jour a chaque cran de molette). Comparer a la main avec lancer_test.bat.
setlocal
set "PODOGEST_SANS_H1=1"
call "%~dp0lancer_test.bat" %*
endlocal
