#!/usr/bin/env bash
# Redeploy the app on the server through SSM (no SSH): runs /opt/class-review/update.sh there,
# waits for the command and fails if it did not succeed. Used by .github/workflows/deploy.yml.
# Needs: AWS credentials and AWS_REGION in the environment.
set -euo pipefail
: "${AWS_REGION:?AWS_REGION must be set}"
NAME_TAG="${NAME_TAG:-class-review-app}"

instance_id=$(aws ec2 describe-instances --region "$AWS_REGION" \
  --filters "Name=tag:Name,Values=$NAME_TAG" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
if [[ -z "$instance_id" || "$instance_id" == "None" ]]; then
  echo "No running instance tagged Name=$NAME_TAG" >&2
  exit 1
fi

command_id=$(aws ssm send-command --region "$AWS_REGION" --instance-ids "$instance_id" \
  --document-name AWS-RunShellScript --comment "class-review redeploy" \
  --parameters 'commands=["/opt/class-review/update.sh"]' \
  --query Command.CommandId --output text)
echo "SSM command sent; waiting for it to finish"

for _ in $(seq 1 90); do
  status=$(aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$command_id" \
    --instance-id "$instance_id" --query Status --output text 2>/dev/null || echo Pending)
  case "$status" in
    Success)
      echo "Redeploy succeeded"
      exit 0
      ;;
    Failed | Cancelled | TimedOut | Cancelling)
      echo "Redeploy $status. Server output (last lines):" >&2
      aws ssm get-command-invocation --region "$AWS_REGION" --command-id "$command_id" \
        --instance-id "$instance_id" --query StandardErrorContent --output text | tail -n 20 >&2
      exit 1
      ;;
  esac
  sleep 5
done
echo "Redeploy did not finish in time" >&2
exit 1
