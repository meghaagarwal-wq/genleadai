cd /app/backend
export REACT_APP_BACKEND_URL=$(grep REACT_APP_BACKEND_URL /app/frontend/.env | cut -d= -f2)
for f in $(sed 's/::.*//' /app/memory/test_runs/new_failures.txt | sort -u); do
  ids=$(grep "^$f::" /app/memory/test_runs/new_failures.txt | tr '\n' ' ')
  echo "=== $f" 
  timeout 250 python -m pytest $ids -q -p no:cacheprovider -rfE 2>&1 | grep -E "^(FAILED|ERROR) |passed|failed|error" | cut -c1-230
  sleep 65
done
echo DONE
