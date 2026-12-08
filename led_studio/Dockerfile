# LED Studio as a Home Assistant add-on. The app's source is in app/ beside this file, so the build needs
# nothing from the internet but the base image. Everything that is yours (lights, scenes, effects, settings,
# logs) lives in /data, which Home Assistant keeps across updates and includes in its backups.
FROM python:3.12-alpine

RUN apk add --no-cache tzdata

COPY app/ /app/
COPY start.py run.py /
# The effects that come with it are kept aside: start.py copies them into /data, where yours are kept too.
RUN mv /app/studio/my-effects /app/studio/bundled-effects && rm -f /app/install.sh

ENV LED_STUDIO_DATA=/data \
    LED_STUDIO_CONFIG=/data/config.json \
    LED_STUDIO_LAYOUT=/data/layout.json \
    LED_STUDIO_PORT=8097 \
    PYTHONUNBUFFERED=1

STOPSIGNAL SIGINT
ENTRYPOINT ["python", "/run.py"]
