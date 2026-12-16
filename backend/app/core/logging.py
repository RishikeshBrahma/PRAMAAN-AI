import logging


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level, format='%(asctime)s %(levelname)s %(name)s %(message)s')
    logging.getLogger('pramaan').setLevel(level)
    logging.getLogger('uvicorn.access').disabled = True
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpx2').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
