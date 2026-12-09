from app.core.logging.python_logger import PythonLogger


class LoggerFactory:
    @staticmethod
    def get_logger(name: str):
        """Return the configured Python logger implementation."""
        return PythonLogger(name)
