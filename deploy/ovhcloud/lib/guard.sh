#!/bin/sh
# Recusa o posto Windows, as bases locais da Beta e uma execução sem confirmação.
set -eu

confirm_future_install() {
  if [ "${1:-}" != "--confirm-future-install" ]; then
    echo "Recusado. Este passo só corre no futuro VPS, com --confirm-future-install." >&2
    exit 2
  fi
  if [ "$(uname -s)" != "Linux" ]; then
    echo "Recusado. Este passo não corre no posto Windows." >&2
    exit 2
  fi
  db_name="${RALAB_DB_NAME:-ralab5}"
  case "$db_name" in
    ralab5_beta|ralab5_beta_test|ralab5_beta_tmp_*)
      echo "Recusado. O nome da base é uma base local da Beta." >&2
      exit 2
      ;;
  esac
  if [ "${RALAB_ALLOW_DEV_DATABASE:-}" = "1" ]; then
    echo "Recusado. RALAB_ALLOW_DEV_DATABASE não entra na produção." >&2
    exit 2
  fi
  case "${RALAB_DB_PURPOSE:-production}" in
    production) ;;
    *)
      echo "Recusado. A finalidade tem de ser production." >&2
      exit 2
      ;;
  esac
}
