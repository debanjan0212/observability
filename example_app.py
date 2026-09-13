import logging
import time
from otel_app.bootstrap import configure

log = logging.getLogger("example")
tracer = configure()

def main():
    with tracer.start_as_current_span("example.operation") as span:
        span.set_attribute("app.operation", "demo")
        log.info("operation completed")
        time.sleep(0.05)

if __name__ == "__main__":
    main()
