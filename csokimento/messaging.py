"""Helyi MQTT-broker és kliens az első, léptetett prototípushoz."""
import asyncio
import json
import threading

import paho.mqtt.client as mqtt
from amqtt.broker import Broker


class LocalBroker:
    def __init__(self, host, port):
        self.host, self.port = host, port
        self.ready = threading.Event()
        self.error = None

    def start(self):
        self.thread = threading.Thread(target=self._thread, daemon=True)
        self.thread.start()
        if not self.ready.wait(10):
            raise RuntimeError("A helyi MQTT-broker nem indult el")
        if self.error:
            raise RuntimeError(f"MQTT-broker hiba: {self.error}")

    def _thread(self):
        try:
            asyncio.run(self._serve())
        except Exception as exc:
            self.error = exc
            self.ready.set()

    async def _serve(self):
        self.loop = asyncio.get_running_loop()
        self.stop_event = asyncio.Event()
        broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"{self.host}:{self.port}"}},
                         "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}})
        await broker.start()
        self.ready.set()
        try:
            await self.stop_event.wait()
        finally:
            try:
                await broker.shutdown()
            except asyncio.CancelledError:
                # amqtt 0.11.3 esetén a leálló broadcast task megszakítható.
                if not self.stop_event.is_set():
                    raise

    def close(self):
        if getattr(self, "thread", None) and self.thread.is_alive():
            loop = getattr(self, "loop", None)
            stop_event = getattr(self, "stop_event", None)
            if loop and stop_event and not loop.is_closed():
                loop.call_soon_threadsafe(stop_event.set)
            self.thread.join(8)
            if self.thread.is_alive():
                raise RuntimeError("Az MQTT-broker nem állt le")


class Client:
    def __init__(self, name, host, port, topic, handler):
        self.ready = threading.Event()
        self.error = None
        self.handler = handler
        self.topic = topic
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name, protocol=mqtt.MQTTv311)
        self.client.on_connect = self._connected
        self.client.on_subscribe = self._subscribed
        self.client.on_message = self._message
        self.client.connect(host, port, keepalive=30)
        self.client.loop_start()
        if not self.ready.wait(10):
            self.close()
            raise RuntimeError(f"MQTT-feliratkozás időtúllépés: {name}")
        if self.error:
            self.close()
            raise RuntimeError(f"MQTT-feliratkozás hiba: {self.error}")

    def _connected(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            self.error = str(reason)
            self.ready.set()
        else:
            client.subscribe(self.topic, qos=1)

    def _subscribed(self, client, userdata, mid, reasons, properties):
        if any(reason.is_failure for reason in reasons):
            self.error = str(reasons)
        self.ready.set()

    def _message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            if not isinstance(payload, dict):
                return
            self.handler(msg.topic, payload)
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            # Hibás MQTT-üzenet nem módosítja az állapotot.
            return

    def publish(self, topic, payload):
        result = self.client.publish(topic, json.dumps(payload, allow_nan=False), qos=1, retain=False)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"MQTT-publikálási hiba: {result.rc}")
        return result

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()
