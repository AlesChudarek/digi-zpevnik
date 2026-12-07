#!/bin/bash
#
# Celá přejímací sada. Testy běží souběžně - každý má vlastní port a vlastní kopii
# databáze, takže si nepřekážejí. Celá sada asi 2 minuty (7. 12. 2026).
# test_export jde až nakonec a sám: maže a zapisuje skutečnou složku data/exports.
# test_kontrast (barvy ve 12 motivech, ~3 min) jen při změně vzhledu: volba --ui.
# Každý test má pojistku timeout - zaseknutý prohlížeč nesmí viset donekonečna.
#
#   backend/scripts/vsechny_testy.sh            celá sada (bez kontrastu)
#   backend/scripts/vsechny_testy.sh --ui       celá sada i s kontrastem
#   backend/scripts/vsechny_testy.sh test_mobil test_sprava    jen vybrané
#
# Výstup každého testu je v $LOGY/<test>.log, na konci souhrn.

cd "$(dirname "$0")/../.." || exit 1
PY=.venv/bin/python
LOGY="${LOGY:-$(mktemp -d)}"
mkdir -p "$LOGY"
LIMIT=${LIMIT:-420}
SOUBEZNE=(test_sprava test_editor test_editor_ui kontrola_zpevniku test_mobil test_napovedy
          test_pratele test_navrh_strany test_navrh_server test_navrh_zpevnik
          test_ctecka_navrhu test_zpetna_vazba)
NAKONEC=(test_export)
if [ "$1" = --ui ]; then
  SOUBEZNE+=(test_kontrast); shift
fi
if [ $# -gt 0 ]; then
  SOUBEZNE=(); NAKONEC=()
  for t in "$@"; do
    if [ "$t" = test_export ]; then NAKONEC+=("$t"); else SOUBEZNE+=("$t"); fi
  done
fi

zacatek=$(date +%s)
for t in "${SOUBEZNE[@]}"; do
  timeout "$LIMIT" "$PY" "backend/scripts/$t.py" > "$LOGY/$t.log" 2>&1 || echo "❌ skončil s kódem $? (124 = timeout $LIMIT s)" >> "$LOGY/$t.log" &
done
wait
for t in "${NAKONEC[@]}"; do
  timeout "$LIMIT" "$PY" "backend/scripts/$t.py" > "$LOGY/$t.log" 2>&1 || echo "❌ skončil s kódem $? (124 = timeout $LIMIT s)" >> "$LOGY/$t.log"
done

selhalo=0
for t in "${SOUBEZNE[@]}" "${NAKONEC[@]}"; do
  if [ ! -s "$LOGY/$t.log" ]; then
    echo "❌ $t (žádný výstup)"; selhalo=1; continue
  fi
  chyb=$(grep -c '❌' "$LOGY/$t.log")
  if [ "$chyb" -gt 0 ] || grep -q '^Traceback' "$LOGY/$t.log"; then
    echo "❌ $t ($chyb)"; selhalo=1
  else
    echo "✅ $t"
  fi
done
echo "za $(( $(date +%s) - zacatek )) s, logy: $LOGY"
exit $selhalo
