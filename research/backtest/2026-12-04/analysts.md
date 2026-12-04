# Бэктест: импульс пересмотров аналитиков · 2026-12-04
Пересмотры Yahoo по 122 тикерам из 123. Сигнал — чистое число изменений (повышение рейтинга или цели +1, понижение −1) за 5 торговых дней до дня входа; действие в день входа не учитывается (могло выйти после закрытия). Вход по закрытию. «vs list» — против средней бумаги списка. Сравнивать строки между собой; |t| > 2 — заметно.

## Что есть в истории Yahoo (изменения по годам)

| year | tickers | rating | target |
|---|---|---|---|
| 2011 | 1 | 0 | 0 |
| 2012 | 71 | 263 | 1098 |
| 2013 | 69 | 528 | 969 |
| 2014 | 73 | 383 | 964 |
| 2015 | 77 | 427 | 897 |
| 2016 | 77 | 476 | 942 |
| 2017 | 78 | 408 | 590 |
| 2018 | 82 | 470 | 1340 |
| 2019 | 92 | 452 | 1635 |
| 2020 | 101 | 682 | 3624 |
| 2021 | 108 | 493 | 3241 |
| 2022 | 110 | 565 | 4697 |
| 2023 | 111 | 610 | 4914 |
| 2024 | 115 | 584 | 5922 |
| 2025 | 117 | 535 | 6590 |
| 2026 | 122 | 509 | 6554 |

## Сигналы · 5 дн. (опцион 7 к.д.)

| signal | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | 1664 | 13432 | -0.3 | 0.1 | 0.3 | 46.2 | -24.5 | -100.0 | 12.3 | -1.11 | 2.1 |
| analysts cut (net <= -2), short | 1557 | 10634 | -0.5 | -0.2 | 0.1 | 44.8 | -30.6 | -100.0 | 11.7 | -1.60 | 0.5 |
| analysts raise (net +1), long | 1689 | 22267 | 0.6 | 0.3 | 0.0 | 53.4 | -14.6 | -85.8 | 15.1 | 2.92 | 0.1 |
| analysts raise (net >= +2), long | 1668 | 20582 | 0.5 | 0.3 | 0.0 | 53.0 | -16.1 | -87.7 | 14.9 | 2.60 | 0.0 |
| baseline: any covered stock, long | 1695 | 186697 | 0.6 | 0.3 | -0.0 | 53.7 | -14.5 | -84.4 | 15.2 | 3.16 | -1.5 |
| trend long, analysts cutting | 705 | 1099 | 0.3 | -0.0 | -0.3 | 54.4 | -18.2 | -82.9 | 12.6 | 0.62 | -0.6 |
| trend long, analysts quiet | 1665 | 17057 | 0.8 | 0.4 | 0.1 | 54.5 | -14.5 | -81.2 | 14.7 | 3.39 | 0.8 |
| trend long, analysts raising | 1595 | 9888 | 0.6 | 0.3 | 0.1 | 53.1 | -14.6 | -88.3 | 14.5 | 2.53 | 0.5 |
| trend short, analysts cutting | 1422 | 6200 | -0.4 | -0.1 | 0.2 | 45.4 | -29.4 | -100.0 | 11.6 | -1.13 | 0.8 |
| trend short, analysts quiet | 1655 | 16660 | -0.7 | -0.3 | -0.1 | 46.2 | -34.7 | -100.0 | 11.3 | -2.83 | -0.4 |
| trend short, analysts raising | 1049 | 2234 | -0.7 | -0.3 | -0.1 | 46.7 | -37.1 | -100.0 | 12.0 | -1.80 | -0.2 |

## Сигналы по периодам (до/после 2023-06-30) · 5 дн. (опцион 7 к.д.)

| signal | period | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | in-sample | 818 | 6770 | -0.3 | 0.1 | 0.3 | 45.2 | -25.9 | -100.0 | 11.3 | -0.74 | 1.1 |
| analysts cut (net -1), short | out-of-sample | 846 | 6662 | -0.2 | 0.1 | 0.4 | 47.2 | -23.1 | -100.0 | 13.3 | -0.88 | 2.0 |
| analysts cut (net <= -2), short | in-sample | 716 | 4976 | -0.5 | -0.2 | -0.0 | 44.2 | -32.9 | -100.0 | 11.7 | -1.02 | -0.1 |
| analysts cut (net <= -2), short | out-of-sample | 841 | 5658 | -0.4 | -0.1 | 0.2 | 45.3 | -28.6 | -100.0 | 11.7 | -1.30 | 0.8 |
| analysts raise (net +1), long | in-sample | 838 | 9049 | 0.4 | 0.2 | -0.1 | 52.7 | -21.1 | -89.3 | 13.5 | 1.48 | -0.3 |
| analysts raise (net +1), long | out-of-sample | 851 | 13218 | 0.7 | 0.4 | 0.1 | 53.8 | -8.2 | -83.1 | 16.3 | 2.76 | 0.6 |
| analysts raise (net >= +2), long | in-sample | 824 | 7682 | 0.5 | 0.3 | 0.1 | 51.7 | -21.1 | -92.9 | 12.7 | 1.83 | 0.4 |
| analysts raise (net >= +2), long | out-of-sample | 844 | 12900 | 0.5 | 0.2 | -0.1 | 53.8 | -11.1 | -83.7 | 16.2 | 1.84 | -0.4 |
| baseline: any covered stock, long | in-sample | 839 | 87616 | 0.5 | 0.2 | -0.0 | 53.4 | -18.2 | -85.4 | 14.4 | 1.68 | -0.8 |
| baseline: any covered stock, long | out-of-sample | 856 | 99081 | 0.7 | 0.3 | -0.0 | 53.9 | -10.9 | -83.4 | 16.0 | 2.99 | -1.4 |
| trend long, analysts cutting | in-sample | 358 | 611 | 0.3 | -0.1 | -0.4 | 56.6 | -23.3 | -77.8 | 11.8 | 0.41 | -0.6 |
| trend long, analysts cutting | out-of-sample | 347 | 488 | 0.4 | 0.0 | -0.2 | 51.6 | -12.9 | -95.0 | 13.5 | 0.47 | -0.3 |
| trend long, analysts quiet | in-sample | 820 | 7921 | 0.6 | 0.2 | 0.0 | 53.5 | -20.5 | -85.3 | 12.9 | 1.72 | 0.1 |
| trend long, analysts quiet | out-of-sample | 845 | 9136 | 0.9 | 0.6 | 0.3 | 55.3 | -8.7 | -78.0 | 16.3 | 3.16 | 1.2 |
| trend long, analysts raising | in-sample | 777 | 3607 | 0.4 | 0.1 | -0.0 | 51.8 | -19.2 | -91.8 | 11.4 | 1.08 | -0.1 |
| trend long, analysts raising | out-of-sample | 818 | 6281 | 0.8 | 0.5 | 0.2 | 53.9 | -10.1 | -84.8 | 16.3 | 2.53 | 0.9 |
| trend short, analysts cutting | in-sample | 653 | 2815 | -0.3 | -0.0 | 0.2 | 44.3 | -27.1 | -100.0 | 11.6 | -0.54 | 0.5 |
| trend short, analysts cutting | out-of-sample | 769 | 3385 | -0.4 | -0.2 | 0.2 | 46.3 | -31.3 | -100.0 | 11.6 | -1.13 | 0.5 |
| trend short, analysts quiet | in-sample | 805 | 7762 | -0.7 | -0.3 | -0.1 | 46.7 | -34.7 | -100.0 | 11.2 | -1.74 | -0.4 |
| trend short, analysts quiet | out-of-sample | 850 | 8898 | -0.7 | -0.4 | -0.0 | 45.8 | -34.6 | -100.0 | 11.4 | -2.35 | -0.2 |
| trend short, analysts raising | in-sample | 465 | 919 | -0.9 | -0.3 | -0.1 | 44.9 | -41.2 | -100.0 | 11.1 | -1.51 | -0.1 |
| trend short, analysts raising | out-of-sample | 584 | 1315 | -0.6 | -0.3 | -0.1 | 48.0 | -33.9 | -100.0 | 12.7 | -1.07 | -0.2 |

## Сигналы: паника против спокойного рынка · 5 дн. (опцион 7 к.д.)

| signal | panic | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | False | 1274 | 8669 | -0.0 | 0.1 | 0.4 | 48.4 | -22.9 | -100.0 | 12.8 | -0.17 | 2.0 |
| analysts cut (net -1), short | True | 390 | 4763 | -1.0 | -0.2 | 0.2 | 42.2 | -29.7 | -100.0 | 11.4 | -1.50 | 0.7 |
| analysts cut (net <= -2), short | False | 1191 | 6567 | -0.3 | -0.1 | 0.1 | 48.3 | -30.9 | -100.0 | 12.5 | -0.95 | 0.7 |
| analysts cut (net <= -2), short | True | 366 | 4067 | -1.1 | -0.5 | -0.0 | 39.1 | -29.5 | -100.0 | 10.4 | -1.32 | -0.1 |
| analysts raise (net +1), long | False | 1288 | 18573 | 0.5 | 0.3 | 0.1 | 52.8 | -15.2 | -88.4 | 15.2 | 2.51 | 0.7 |
| analysts raise (net +1), long | True | 401 | 3694 | 0.9 | 0.2 | -0.2 | 56.1 | -12.6 | -73.1 | 15.1 | 1.58 | -0.6 |
| analysts raise (net >= +2), long | False | 1276 | 17390 | 0.4 | 0.2 | 0.0 | 52.7 | -16.9 | -88.8 | 15.1 | 2.04 | 0.2 |
| analysts raise (net >= +2), long | True | 392 | 3192 | 0.9 | 0.3 | -0.1 | 54.6 | -13.4 | -80.0 | 14.1 | 1.61 | -0.2 |
| baseline: any covered stock, long | False | 1289 | 143830 | 0.4 | 0.2 | -0.0 | 52.5 | -16.5 | -89.5 | 14.7 | 2.53 | -1.6 |
| baseline: any covered stock, long | True | 406 | 42867 | 1.1 | 0.5 | -0.0 | 57.6 | -8.2 | -67.3 | 16.8 | 1.99 | -0.3 |
| trend long, analysts cutting | False | 547 | 843 | 0.3 | 0.1 | -0.1 | 54.9 | -16.3 | -82.1 | 13.3 | 0.51 | -0.1 |
| trend long, analysts cutting | True | 158 | 256 | 0.4 | -0.5 | -1.1 | 52.7 | -24.7 | -87.3 | 10.2 | 0.35 | -0.9 |
| trend long, analysts quiet | False | 1280 | 14111 | 0.6 | 0.4 | 0.2 | 53.7 | -15.6 | -84.1 | 14.9 | 2.60 | 1.0 |
| trend long, analysts quiet | True | 385 | 2946 | 1.4 | 0.6 | 0.1 | 58.1 | -10.9 | -67.7 | 13.9 | 2.19 | 0.2 |
| trend long, analysts raising | False | 1255 | 8396 | 0.6 | 0.4 | 0.2 | 52.5 | -13.5 | -90.0 | 14.9 | 2.28 | 0.9 |
| trend long, analysts raising | True | 340 | 1492 | 0.7 | 0.1 | -0.2 | 56.6 | -18.3 | -73.0 | 12.3 | 1.11 | -0.5 |
| trend short, analysts cutting | False | 1113 | 3906 | -0.1 | 0.1 | 0.3 | 48.3 | -28.5 | -100.0 | 12.3 | -0.37 | 1.1 |
| trend short, analysts cutting | True | 309 | 2294 | -1.3 | -0.7 | -0.2 | 40.4 | -32.5 | -100.0 | 10.4 | -1.35 | -0.5 |
| trend short, analysts quiet | False | 1280 | 12527 | -0.4 | -0.2 | 0.0 | 47.0 | -33.3 | -100.0 | 11.0 | -1.80 | 0.1 |
| trend short, analysts quiet | True | 375 | 4133 | -1.6 | -0.8 | -0.3 | 43.9 | -39.2 | -100.0 | 12.1 | -2.24 | -0.8 |
| trend short, analysts raising | False | 827 | 1813 | -0.5 | -0.2 | -0.0 | 47.7 | -35.0 | -100.0 | 11.9 | -1.07 | -0.0 |
| trend short, analysts raising | True | 222 | 421 | -1.7 | -0.8 | -0.3 | 42.5 | -45.2 | -100.0 | 12.6 | -1.70 | -0.5 |

## Сигналы · 10 дн. (опцион 14 к.д.)

| signal | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | 1664 | 13432 | -0.7 | 0.0 | 0.6 | 44.9 | -30.2 | -100.0 | 11.9 | -1.51 | 1.9 |
| analysts cut (net <= -2), short | 1557 | 10634 | -0.9 | -0.3 | 0.2 | 42.1 | -34.1 | -100.0 | 11.0 | -1.81 | 0.5 |
| analysts raise (net +1), long | 1689 | 22267 | 1.3 | 0.6 | 0.1 | 54.8 | -9.7 | -79.2 | 16.7 | 3.41 | 0.4 |
| analysts raise (net >= +2), long | 1668 | 20582 | 1.1 | 0.5 | -0.1 | 53.8 | -13.1 | -83.0 | 15.7 | 2.76 | -0.3 |
| baseline: any covered stock, long | 1690 | 186087 | 1.2 | 0.5 | -0.0 | 54.8 | -10.2 | -79.3 | 16.4 | 3.37 | -1.1 |
| trend long, analysts cutting | 705 | 1099 | 0.1 | -0.5 | -0.9 | 49.1 | -25.3 | -100.0 | 12.6 | 0.09 | -1.0 |
| trend long, analysts quiet | 1660 | 16950 | 1.4 | 0.7 | 0.2 | 54.5 | -12.0 | -80.1 | 15.4 | 3.07 | 0.6 |
| trend long, analysts raising | 1595 | 9888 | 1.2 | 0.6 | 0.1 | 54.0 | -10.2 | -83.0 | 15.9 | 2.50 | 0.3 |
| trend short, analysts cutting | 1422 | 6200 | -0.8 | -0.2 | 0.3 | 42.9 | -35.0 | -100.0 | 10.3 | -1.28 | 0.6 |
| trend short, analysts quiet | 1650 | 16433 | -1.3 | -0.6 | -0.1 | 46.0 | -38.3 | -100.0 | 10.7 | -2.81 | -0.2 |
| trend short, analysts raising | 1049 | 2234 | -1.0 | -0.3 | 0.2 | 46.2 | -37.6 | -100.0 | 12.0 | -1.37 | 0.3 |

## Сигналы по периодам (до/после 2023-06-30) · 10 дн. (опцион 14 к.д.)

| signal | period | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | in-sample | 818 | 6770 | -0.7 | 0.0 | 0.5 | 43.0 | -34.3 | -100.0 | 10.5 | -1.04 | 1.1 |
| analysts cut (net -1), short | out-of-sample | 846 | 6662 | -0.6 | -0.0 | 0.6 | 46.9 | -26.2 | -100.0 | 13.2 | -1.10 | 1.6 |
| analysts cut (net <= -2), short | in-sample | 716 | 4976 | -1.1 | -0.5 | -0.1 | 40.6 | -37.7 | -100.0 | 10.4 | -1.22 | -0.2 |
| analysts cut (net <= -2), short | out-of-sample | 841 | 5658 | -0.8 | -0.2 | 0.4 | 43.3 | -31.1 | -100.0 | 11.5 | -1.38 | 0.9 |
| analysts raise (net +1), long | in-sample | 838 | 9049 | 1.2 | 0.6 | 0.2 | 55.3 | -15.4 | -78.6 | 15.2 | 2.29 | 0.4 |
| analysts raise (net +1), long | out-of-sample | 851 | 13218 | 1.3 | 0.7 | 0.0 | 54.5 | -4.0 | -79.7 | 17.8 | 2.53 | 0.1 |
| analysts raise (net >= +2), long | in-sample | 824 | 7682 | 0.9 | 0.3 | -0.1 | 52.6 | -21.4 | -88.7 | 12.4 | 1.68 | -0.4 |
| analysts raise (net >= +2), long | out-of-sample | 844 | 12900 | 1.2 | 0.6 | -0.0 | 54.5 | -5.1 | -79.4 | 17.7 | 2.21 | -0.0 |
| baseline: any covered stock, long | in-sample | 839 | 87616 | 1.0 | 0.4 | -0.0 | 54.8 | -14.6 | -79.5 | 15.2 | 1.95 | -0.6 |
| baseline: any covered stock, long | out-of-sample | 851 | 98471 | 1.3 | 0.6 | -0.0 | 54.7 | -5.8 | -79.0 | 17.4 | 2.95 | -1.1 |
| trend long, analysts cutting | in-sample | 358 | 611 | 0.4 | -0.3 | -0.8 | 50.9 | -27.6 | -96.1 | 11.8 | 0.25 | -0.7 |
| trend long, analysts cutting | out-of-sample | 347 | 488 | -0.2 | -0.6 | -1.0 | 46.9 | -22.8 | -100.0 | 13.7 | -0.12 | -0.7 |
| trend long, analysts quiet | in-sample | 820 | 7921 | 1.1 | 0.4 | -0.0 | 53.8 | -18.3 | -84.5 | 13.6 | 1.61 | -0.0 |
| trend long, analysts quiet | out-of-sample | 840 | 9029 | 1.7 | 1.1 | 0.4 | 55.2 | -5.9 | -76.4 | 16.9 | 2.84 | 1.0 |
| trend long, analysts raising | in-sample | 777 | 3607 | 0.8 | 0.2 | -0.2 | 53.0 | -17.6 | -87.7 | 11.8 | 1.19 | -0.3 |
| trend long, analysts raising | out-of-sample | 818 | 6281 | 1.6 | 1.0 | 0.4 | 54.6 | -3.2 | -79.5 | 18.2 | 2.32 | 0.7 |
| trend short, analysts cutting | in-sample | 653 | 2815 | -0.6 | 0.1 | 0.5 | 40.6 | -32.7 | -100.0 | 10.2 | -0.55 | 0.7 |
| trend short, analysts cutting | out-of-sample | 769 | 3385 | -1.0 | -0.5 | 0.1 | 44.7 | -37.0 | -100.0 | 10.4 | -1.30 | 0.2 |
| trend short, analysts quiet | in-sample | 805 | 7762 | -1.4 | -0.6 | -0.2 | 44.9 | -39.1 | -100.0 | 10.3 | -1.86 | -0.5 |
| trend short, analysts quiet | out-of-sample | 845 | 8671 | -1.2 | -0.6 | 0.1 | 47.0 | -37.5 | -100.0 | 11.0 | -2.20 | 0.2 |
| trend short, analysts raising | in-sample | 465 | 919 | -1.6 | -0.4 | 0.0 | 40.7 | -47.4 | -100.0 | 11.2 | -1.52 | 0.1 |
| trend short, analysts raising | out-of-sample | 584 | 1315 | -0.6 | -0.1 | 0.3 | 50.0 | -29.8 | -100.0 | 12.6 | -0.54 | 0.4 |

## Сигналы: паника против спокойного рынка · 10 дн. (опцион 14 к.д.)

| signal | panic | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | False | 1274 | 8669 | -0.2 | 0.2 | 0.6 | 48.9 | -26.3 | -100.0 | 12.9 | -0.42 | 1.9 |
| analysts cut (net -1), short | True | 390 | 4763 | -2.2 | -0.5 | 0.4 | 37.7 | -42.9 | -100.0 | 10.0 | -1.95 | 0.6 |
| analysts cut (net <= -2), short | False | 1191 | 6567 | -0.5 | -0.2 | 0.2 | 47.6 | -32.4 | -100.0 | 12.4 | -0.99 | 0.6 |
| analysts cut (net <= -2), short | True | 366 | 4067 | -2.3 | -0.9 | -0.0 | 33.2 | -39.7 | -100.0 | 8.6 | -1.66 | -0.0 |
| analysts raise (net +1), long | False | 1288 | 18573 | 0.9 | 0.5 | 0.1 | 53.5 | -11.7 | -85.3 | 16.5 | 2.24 | 0.3 |
| analysts raise (net +1), long | True | 401 | 3694 | 2.5 | 1.1 | 0.2 | 61.4 | -3.1 | -56.7 | 17.9 | 2.76 | 0.3 |
| analysts raise (net >= +2), long | False | 1276 | 17390 | 0.9 | 0.5 | 0.1 | 53.2 | -13.3 | -85.5 | 16.0 | 2.14 | 0.3 |
| analysts raise (net >= +2), long | True | 392 | 3192 | 1.7 | 0.3 | -0.6 | 57.0 | -12.6 | -69.2 | 14.3 | 1.76 | -0.8 |
| baseline: any covered stock, long | False | 1288 | 143708 | 0.8 | 0.4 | -0.0 | 53.1 | -11.9 | -86.4 | 16.2 | 2.49 | -1.1 |
| baseline: any covered stock, long | True | 402 | 42379 | 2.3 | 0.9 | -0.0 | 60.6 | -4.7 | -56.8 | 17.0 | 2.32 | -0.5 |
| trend long, analysts cutting | False | 547 | 843 | -0.2 | -0.4 | -0.7 | 46.9 | -26.0 | -100.0 | 12.6 | -0.15 | -0.7 |
| trend long, analysts cutting | True | 158 | 256 | 1.0 | -0.8 | -1.8 | 56.6 | -22.7 | -75.3 | 12.9 | 0.41 | -0.8 |
| trend long, analysts quiet | False | 1279 | 14083 | 1.0 | 0.6 | 0.2 | 53.2 | -12.0 | -84.6 | 15.6 | 2.21 | 0.7 |
| trend long, analysts quiet | True | 381 | 2867 | 2.6 | 1.0 | 0.2 | 60.9 | -12.1 | -61.8 | 14.1 | 2.18 | 0.2 |
| trend long, analysts raising | False | 1255 | 8396 | 1.0 | 0.7 | 0.2 | 52.6 | -11.4 | -89.0 | 16.0 | 1.93 | 0.5 |
| trend long, analysts raising | True | 340 | 1492 | 1.8 | 0.5 | -0.2 | 61.7 | -6.0 | -57.6 | 15.3 | 1.71 | -0.2 |
| trend short, analysts cutting | False | 1113 | 3906 | -0.3 | 0.0 | 0.4 | 48.3 | -32.4 | -100.0 | 11.9 | -0.49 | 0.8 |
| trend short, analysts cutting | True | 309 | 2294 | -2.7 | -1.0 | -0.2 | 33.6 | -44.3 | -100.0 | 7.6 | -1.45 | -0.1 |
| trend short, analysts quiet | False | 1279 | 12477 | -0.8 | -0.5 | -0.0 | 47.3 | -35.3 | -100.0 | 11.0 | -1.92 | -0.1 |
| trend short, analysts quiet | True | 371 | 3956 | -2.8 | -1.0 | -0.2 | 42.0 | -48.8 | -100.0 | 9.5 | -2.13 | -0.3 |
| trend short, analysts raising | False | 827 | 1813 | -0.5 | -0.1 | 0.3 | 49.4 | -33.2 | -100.0 | 12.8 | -0.64 | 0.4 |
| trend short, analysts raising | True | 222 | 421 | -2.9 | -1.0 | -0.1 | 32.3 | -54.1 | -100.0 | 8.8 | -1.69 | -0.1 |

## Сигналы · 20 дн. (опцион 28 к.д.)

| signal | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | 1654 | 13316 | -1.9 | -0.5 | 0.6 | 42.8 | -35.9 | -100.0 | 10.3 | -2.08 | 1.0 |
| analysts cut (net <= -2), short | 1547 | 10521 | -2.1 | -0.8 | 0.3 | 41.5 | -41.7 | -100.0 | 8.8 | -2.01 | 0.4 |
| analysts raise (net +1), long | 1679 | 22178 | 2.5 | 1.2 | 0.1 | 55.5 | -3.5 | -75.0 | 18.1 | 3.42 | 0.1 |
| analysts raise (net >= +2), long | 1658 | 20483 | 2.3 | 0.9 | -0.2 | 55.9 | -7.8 | -74.2 | 17.0 | 2.77 | -0.3 |
| baseline: any covered stock, long | 1680 | 184867 | 2.4 | 1.1 | -0.0 | 56.1 | -2.8 | -72.0 | 18.2 | 3.60 | -1.1 |
| trend long, analysts cutting | 701 | 1094 | 0.6 | -0.4 | -1.3 | 52.9 | -19.0 | -84.2 | 13.4 | 0.32 | -0.7 |
| trend long, analysts quiet | 1650 | 16796 | 2.9 | 1.5 | 0.4 | 56.2 | -2.6 | -70.1 | 17.4 | 2.77 | 0.6 |
| trend long, analysts raising | 1585 | 9807 | 2.3 | 1.1 | 0.1 | 55.6 | -3.7 | -75.0 | 17.3 | 2.30 | 0.1 |
| trend short, analysts cutting | 1412 | 6115 | -2.0 | -0.7 | 0.4 | 40.8 | -39.2 | -100.0 | 8.9 | -1.56 | 0.4 |
| trend short, analysts quiet | 1640 | 16230 | -2.6 | -1.2 | -0.2 | 44.6 | -42.3 | -100.0 | 10.1 | -2.84 | -0.3 |
| trend short, analysts raising | 1043 | 2214 | -2.3 | -0.8 | 0.3 | 47.4 | -40.3 | -100.0 | 10.4 | -1.39 | 0.2 |

## Сигналы по периодам (до/после 2023-06-30) · 20 дн. (опцион 28 к.д.)

| signal | period | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | in-sample | 818 | 6770 | -2.1 | -0.6 | 0.3 | 41.0 | -39.6 | -100.0 | 9.3 | -1.45 | 0.3 |
| analysts cut (net -1), short | out-of-sample | 836 | 6546 | -1.7 | -0.4 | 0.9 | 44.7 | -32.3 | -100.0 | 11.4 | -1.53 | 1.1 |
| analysts cut (net <= -2), short | in-sample | 716 | 4976 | -2.2 | -0.7 | 0.1 | 42.1 | -40.7 | -100.0 | 7.8 | -1.16 | 0.1 |
| analysts cut (net <= -2), short | out-of-sample | 831 | 5545 | -2.1 | -0.9 | 0.5 | 41.0 | -42.5 | -100.0 | 9.7 | -1.85 | 0.5 |
| analysts raise (net +1), long | in-sample | 838 | 9049 | 2.3 | 0.9 | 0.0 | 56.9 | -10.9 | -70.9 | 16.1 | 2.24 | 0.0 |
| analysts raise (net +1), long | out-of-sample | 841 | 13129 | 2.7 | 1.5 | 0.1 | 54.6 | 3.9 | -78.2 | 19.4 | 2.59 | 0.2 |
| analysts raise (net >= +2), long | in-sample | 824 | 7682 | 2.1 | 0.6 | -0.2 | 55.7 | -14.3 | -76.8 | 14.9 | 1.77 | -0.3 |
| analysts raise (net >= +2), long | out-of-sample | 834 | 12801 | 2.4 | 1.2 | -0.1 | 56.1 | -1.4 | -72.9 | 18.3 | 2.15 | -0.2 |
| baseline: any covered stock, long | in-sample | 839 | 87616 | 2.3 | 0.8 | -0.0 | 56.4 | -8.1 | -72.6 | 16.8 | 2.19 | -0.5 |
| baseline: any covered stock, long | out-of-sample | 841 | 97251 | 2.6 | 1.3 | -0.0 | 55.9 | 2.5 | -71.3 | 19.4 | 3.00 | -1.1 |
| trend long, analysts cutting | in-sample | 358 | 611 | 0.6 | -0.5 | -1.4 | 54.0 | -26.4 | -82.4 | 11.1 | 0.20 | -0.6 |
| trend long, analysts cutting | out-of-sample | 343 | 483 | 0.7 | -0.3 | -1.3 | 51.6 | -11.4 | -94.3 | 16.4 | 0.25 | -0.5 |
| trend long, analysts quiet | in-sample | 820 | 7921 | 2.3 | 0.8 | -0.0 | 54.3 | -13.1 | -80.8 | 14.4 | 1.43 | -0.0 |
| trend long, analysts quiet | out-of-sample | 830 | 8875 | 3.4 | 2.2 | 0.8 | 57.9 | 7.8 | -58.9 | 20.1 | 2.64 | 0.9 |
| trend long, analysts raising | in-sample | 777 | 3607 | 1.8 | 0.6 | -0.2 | 56.9 | -8.6 | -71.3 | 14.8 | 1.26 | -0.2 |
| trend long, analysts raising | out-of-sample | 808 | 6200 | 2.8 | 1.7 | 0.3 | 54.8 | 1.0 | -78.5 | 18.8 | 1.99 | 0.3 |
| trend short, analysts cutting | in-sample | 653 | 2815 | -1.5 | -0.1 | 0.7 | 39.7 | -34.7 | -100.0 | 9.1 | -0.71 | 0.5 |
| trend short, analysts cutting | out-of-sample | 759 | 3300 | -2.5 | -1.3 | 0.1 | 41.8 | -43.1 | -100.0 | 8.8 | -1.56 | 0.1 |
| trend short, analysts quiet | in-sample | 805 | 7762 | -3.1 | -1.5 | -0.7 | 42.6 | -44.8 | -100.0 | 9.4 | -2.07 | -0.8 |
| trend short, analysts quiet | out-of-sample | 835 | 8468 | -2.2 | -1.0 | 0.4 | 46.4 | -40.0 | -100.0 | 10.8 | -1.98 | 0.5 |
| trend short, analysts raising | in-sample | 465 | 919 | -2.9 | -0.9 | 0.0 | 45.5 | -50.0 | -100.0 | 8.5 | -1.21 | 0.0 |
| trend short, analysts raising | out-of-sample | 578 | 1295 | -1.8 | -0.7 | 0.6 | 48.8 | -32.5 | -100.0 | 11.8 | -0.79 | 0.3 |

## Сигналы: паника против спокойного рынка · 20 дн. (опцион 28 к.д.)

| signal | panic | days | events | avg % | vs SPY % | vs list % | hit % | option avg % | option median % | option x2 % | t | t vs list |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| analysts cut (net -1), short | False | 1267 | 8580 | -1.0 | -0.2 | 0.7 | 48.3 | -30.5 | -100.0 | 12.1 | -1.01 | 1.0 |
| analysts cut (net -1), short | True | 387 | 4736 | -4.9 | -1.4 | 0.4 | 32.8 | -53.6 | -100.0 | 7.2 | -2.23 | 0.3 |
| analysts cut (net <= -2), short | False | 1184 | 6484 | -1.3 | -0.6 | 0.3 | 48.7 | -38.9 | -100.0 | 10.6 | -1.23 | 0.4 |
| analysts cut (net <= -2), short | True | 363 | 4037 | -4.8 | -1.5 | 0.3 | 30.0 | -50.8 | -100.0 | 5.7 | -1.73 | 0.2 |
| analysts raise (net +1), long | False | 1281 | 18508 | 1.9 | 1.1 | 0.2 | 53.7 | -5.0 | -83.0 | 17.9 | 2.39 | 0.5 |
| analysts raise (net +1), long | True | 398 | 3670 | 4.6 | 1.3 | -0.5 | 64.9 | 1.5 | -46.0 | 19.1 | 2.65 | -0.3 |
| analysts raise (net >= +2), long | False | 1269 | 17315 | 1.7 | 0.9 | 0.0 | 54.7 | -9.8 | -79.3 | 17.2 | 2.08 | 0.0 |
| analysts raise (net >= +2), long | True | 389 | 3168 | 4.2 | 1.0 | -0.8 | 62.8 | -1.4 | -57.1 | 16.2 | 1.87 | -0.4 |
| baseline: any covered stock, long | False | 1281 | 142854 | 1.6 | 0.9 | -0.0 | 53.9 | -5.4 | -81.7 | 17.8 | 2.48 | -0.7 |
| baseline: any covered stock, long | True | 399 | 42013 | 4.9 | 1.7 | -0.1 | 63.8 | 5.7 | -44.9 | 19.6 | 2.80 | -0.8 |
| trend long, analysts cutting | False | 544 | 840 | -0.3 | -0.6 | -1.3 | 49.3 | -19.3 | -100.0 | 15.0 | -0.14 | -0.7 |
| trend long, analysts cutting | True | 157 | 254 | 3.9 | 0.6 | -1.3 | 65.0 | -18.1 | -42.8 | 8.3 | 0.85 | -0.3 |
| trend long, analysts quiet | False | 1272 | 13967 | 2.1 | 1.4 | 0.5 | 54.9 | -2.3 | -74.7 | 17.9 | 2.21 | 0.8 |
| trend long, analysts quiet | True | 378 | 2829 | 5.2 | 1.9 | 0.2 | 62.9 | -3.5 | -52.5 | 14.9 | 1.73 | 0.1 |
| trend long, analysts raising | False | 1248 | 8333 | 2.0 | 1.3 | 0.3 | 53.8 | -5.0 | -82.5 | 17.4 | 1.76 | 0.4 |
| trend long, analysts raising | True | 337 | 1474 | 3.5 | 0.7 | -0.9 | 65.3 | 1.0 | -49.4 | 17.1 | 1.62 | -0.4 |
| trend short, analysts cutting | False | 1106 | 3839 | -1.1 | -0.5 | 0.5 | 48.1 | -36.5 | -100.0 | 11.1 | -0.81 | 0.4 |
| trend short, analysts cutting | True | 306 | 2276 | -5.5 | -1.8 | 0.0 | 28.6 | -49.0 | -100.0 | 5.1 | -1.57 | 0.0 |
| trend short, analysts quiet | False | 1272 | 12331 | -1.6 | -0.9 | 0.0 | 46.7 | -36.7 | -100.0 | 11.5 | -1.74 | 0.1 |
| trend short, analysts quiet | True | 368 | 3899 | -6.2 | -2.6 | -0.8 | 37.9 | -61.7 | -100.0 | 5.8 | -2.52 | -0.6 |
| trend short, analysts raising | False | 822 | 1801 | -1.5 | -0.6 | 0.3 | 49.8 | -33.8 | -100.0 | 11.7 | -0.81 | 0.2 |
| trend short, analysts raising | True | 221 | 413 | -5.3 | -1.3 | 0.5 | 37.3 | -64.7 | -100.0 | 5.1 | -1.47 | 0.2 |
