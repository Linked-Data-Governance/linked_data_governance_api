#!/bin/bash

# Load .env file into environment
set -a
source ./.env
set +a

CONTAINER_NAME="linked_data_governance_db"
MONGO_DB_NAME="linked_data_governance"

# Use the values in the script
MONGO_INIT_SCRIPT=$(mktemp)

cat <<EOF > "$MONGO_INIT_SCRIPT"
use $MONGO_DB_NAME;
db.createCollection("projects");
db.createUser({
  user: "$MONGO_INITDB_ROOT_USERNAME",
  pwd: "$MONGO_INITDB_ROOT_PASSWORD",
  roles: [{ role: "readWrite", db: "$MONGO_DB_NAME" }]
});
EOF

echo "Initializing MongoDB..."

docker exec -i $CONTAINER_NAME mongosh \
  -u "$MONGO_INITDB_ROOT_USERNAME" \
  -p "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin < "$MONGO_INIT_SCRIPT"

rm "$MONGO_INIT_SCRIPT"
echo "✅ Initialization complete."
