"""Worker (squelette) : consommera l'inbox/outbox et executera le graphe LangGraph."""
import signal
import time

running = True


def _stop(*_):
    global running
    running = False


signal.signal(signal.SIGTERM, _stop)
signal.signal(signal.SIGINT, _stop)

if __name__ == "__main__":
    print("worker started (skeleton)", flush=True)
    while running:
        time.sleep(5)
