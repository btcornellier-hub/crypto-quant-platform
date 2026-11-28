#!/usr/bin/env bash
# Owner risk controls. Examples:
#   bash /opt/crypto-quant-platform/scripts/risk.sh status
#   bash /opt/crypto-quant-platform/scripts/risk.sh resume --bot v2-reference --code 123456 --reason "reviewed losses"
#   bash /opt/crypto-quant-platform/scripts/risk.sh approve-limits --code 123456 --note "why"
cd /opt/crypto-quant-platform && docker compose exec -T risk python -m cqp.cli "$@"
