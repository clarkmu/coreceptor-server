FROM image-registry.openshift-image-registry.svc:5000/dept-tcs/coreceptor-server@sha256:922cec1dbcc9a2ed81e7ba86e177be9cc257bde5023c598f826478ba31735354

COPY --chown=1001:0 app/main.py /app/main.py
COPY --chown=1001:0 app/coreceptor.py /app/coreceptor.py
COPY --chown=1001:0 app/app_utils.py /app/app_utils.py
