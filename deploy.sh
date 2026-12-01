#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")"

NAMESPACE="dept-tcs"
DEPLOYMENT="coreceptor-server"
BUILD_CONFIG="coreceptor-server-patch"
IMAGE_STREAM="coreceptor-server"
ROUTE="https://coreceptor-server-dept-tcs.apps.cloudapps.unc.edu"

echo "Checking OpenShift authentication..."
oc whoami

CURRENT_IMAGE=$(oc get istag "${IMAGE_STREAM}:latest" \
    -n "$NAMESPACE" \
    -o jsonpath='{.image.metadata.name}')

echo
echo "Current production image:"
echo "$CURRENT_IMAGE"
echo
echo "Local Git status:"
git status --short

echo
echo "WARNING: A successful build will automatically update production."
echo "Ensure no Coreceptor analysis jobs are currently running."
echo

read -r -p "Deploy to production? [y/N] " CONFIRM

case "$CONFIRM" in
    y|Y|yes|YES) ;;
    *)
        echo "Deployment cancelled."
        exit 0
        ;;
esac

ROLLBACK_TAG="rollback-$(date -u +%Y%m%d-%H%M%S)"

echo
echo "Preserving current production image..."

oc tag \
    "${IMAGE_STREAM}@${CURRENT_IMAGE}" \
    "${IMAGE_STREAM}:${ROLLBACK_TAG}" \
    -n "$NAMESPACE"

BUILD_DIR=$(mktemp -d)
trap 'rm -rf "$BUILD_DIR"' EXIT

mkdir -p "$BUILD_DIR/app"
mkdir -p "$BUILD_DIR/deployment/openshift"

cp app/main.py \
   app/coreceptor.py \
   app/app_utils.py \
   "$BUILD_DIR/app/"

cp deployment/openshift/Dockerfile \
   "$BUILD_DIR/deployment/openshift/"

echo
echo "Starting OpenShift binary build..."

oc start-build "$BUILD_CONFIG" \
    --from-dir="$BUILD_DIR" \
    --follow \
    --wait \
    -n "$NAMESPACE"

NEW_IMAGE=$(oc get istag "${IMAGE_STREAM}:latest" \
    -n "$NAMESPACE" \
    -o jsonpath='{.image.metadata.name}')

EXPECTED_IMAGE="image-registry.openshift-image-registry.svc:5000/${NAMESPACE}/${IMAGE_STREAM}@${NEW_IMAGE}"

echo
echo "Waiting for image-change trigger..."

for ((i=0; i<60; i++)); do
    DEPLOYED_IMAGE=$(oc get deployment "$DEPLOYMENT" \
        -n "$NAMESPACE" \
        -o jsonpath='{.spec.template.spec.containers[0].image}')

    if [[ "$DEPLOYED_IMAGE" == "$EXPECTED_IMAGE" ]]; then
        break
    fi

    sleep 2
done

if [[ "$DEPLOYED_IMAGE" != "$EXPECTED_IMAGE" ]]; then
    echo "ERROR: Deployment has not picked up the new image."
    exit 1
fi

echo
echo "Waiting for production rollout..."

oc rollout status "deployment/${DEPLOYMENT}" \
    -n "$NAMESPACE" \
    --timeout=300s

echo
echo "Verifying CORS..."

for DOMAIN in primer-id.org primer-id.com; do
    HEADERS=$(curl -fsS -D - -o /dev/null \
        -X OPTIONS "${ROUTE}/submit" \
        -H "Origin: https://${DOMAIN}" \
        -H "Access-Control-Request-Method: POST")

    if printf '%s\n' "$HEADERS" | tr -d '\r' | \
        grep -qiFx "access-control-allow-origin: https://${DOMAIN}"; then
        echo "PASS: ${DOMAIN}"
    else
        echo "FAIL: ${DOMAIN}"
        exit 1
    fi
done

echo
echo "Deployment successful."
echo
echo "Production image: ${NEW_IMAGE}"
echo "Rollback tag: ${ROLLBACK_TAG}"
