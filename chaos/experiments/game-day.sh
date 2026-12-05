#!/usr/bin/env bash
set -Eeuo pipefail
DRY_RUN="${DRY_RUN:-true}"
CHAOS_APPROVED="${CHAOS_APPROVED:-NO}"
RDS_ID="${RDS_ID:-coworking-db}"
LAMBDA_NAME="${LAMBDA_NAME:-catalog-lambda}"
QUEUE_URL="${QUEUE_URL:-}"
MESSAGES="${MESSAGES:-10}"
[[ "$MESSAGES" =~ ^[0-9]+$ ]] && (( MESSAGES <= 10000 )) || { echo "MESSAGES debe estar entre 0 y 10000"; exit 1; }
if [[ "$DRY_RUN" != true && "$CHAOS_APPROVED" != YES ]]; then
  echo "Para ejecutar operaciones reales usa DRY_RUN=false y CHAOS_APPROVED=YES."
  exit 1
fi
run() {
  printf 'Comando: '; printf '%q ' "$@"; printf '\n'
  if [[ "$DRY_RUN" == true ]]; then
    echo "[SIMULACIÓN]"
  else
    "$@"
  fi
}
restore_lambda() {
  if [[ "${changed:-false}" == true ]]; then
    if [[ "$original" == None ]]; then
      aws lambda delete-function-concurrency --function-name "$LAMBDA_NAME"
    else
      aws lambda put-function-concurrency --function-name "$LAMBDA_NAME" --reserved-concurrent-executions "$original"
    fi
  fi
}
echo "1. Reinicio de RDS"
run aws rds reboot-db-instance --db-instance-identifier "$RDS_ID"
echo "2. Reducción temporal de concurrencia Lambda"
if [[ "$DRY_RUN" != true ]]; then
  original="$(aws lambda get-function-concurrency --function-name "$LAMBDA_NAME" --query ReservedConcurrentExecutions --output text)"
  trap restore_lambda EXIT
  changed=true
fi
run aws lambda put-function-concurrency --function-name "$LAMBDA_NAME" --reserved-concurrent-executions 1
if [[ "$DRY_RUN" != true ]]; then
  sleep 10
  restore_lambda
  changed=false
fi
echo "3. Contrato incompatible: probar con una versión aislada del catálogo. No se despliega código desde este script."
echo "4. Mensajes de prueba SQS"
if [[ -n "$QUEUE_URL" ]]; then
  for ((i=1; i<=MESSAGES; i++)); do
    run aws sqs send-message --queue-url "$QUEUE_URL" --message-body "{\"test\":$i}"
  done
else
  echo "Define QUEUE_URL para incluir este escenario."
fi
echo "5. Autenticación OpenAI: usar AI_PROVIDER=openai y una clave ficticia únicamente en un entorno aislado."
echo "Revisar métricas, alertas, trazas y logs. Este script no verifica automáticamente los resultados."
