# Pokój Studio

Prosta strona do wizualizacji wnętrz: wrzucasz zdjęcie pokoju, wklejasz screenshot
elementu (lampa, sofa, dywan…), piszesz „zamień lampę” — i dostajesz nową wersję
pokoju z suwakiem przed/po.

## Jak używać
1. Otwórz `index.html` w przeglądarce (Chrome / Safari / Edge) — wystarczy dwuklik.
2. ⚙️ Ustawienia → wklej klucz API OpenAI (platform.openai.com → API keys).
   Klucz zostaje tylko w tej przeglądarce.
3. Wrzuć / wklej (Ctrl+V) zdjęcie pokoju, potem screenshot elementu.
4. Napisz polecenie i kliknij „Zmień pokój”.
5. „Kontynuuj od tej wersji” — wynik staje się nowym pokojem bazowym.

Historia wersji zapisuje się w przeglądarce. Generowanie używa modelu
`gpt-image-1` (zmienisz w ustawieniach). Konto API OpenAI jest płatne osobno
od subskrypcji ChatGPT — średnia jakość to zwykle kilkadziesiąt groszy za obraz.
