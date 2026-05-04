import sys

class UI:
    """
    Clase para manejar la interfaz de usuario de la consola.
    Proporciona métodos para imprimir mensajes formateados con colores
    y símbolos para indicar el progreso y los resultados.
    """
    
    # Códigos ANSI para colores
    RESET = "\033[0m"
    BOLD = "\033[1m"
    GREEN = "\033[92m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    
    # Símbolos
    TICK = "✓"
    CROSS = "✗"
    DOT = "•"
    ARROW = "»"

    def _print(self, message: str, color: str = "", end: str = "\n"):
        """Método interno para imprimir mensajes con formato."""
        print(f"{color}{message}{self.RESET}", end=end)
        sys.stdout.flush()

    def start_task(self, title: str):
        """Imprime un mensaje para iniciar una nueva tarea principal."""
        self._print(f"\n{self.BOLD}{self.BLUE}» {title}{self.RESET}\n")

    def end_task(self):
        """Imprime un mensaje de finalización."""
        self._print(f"\n{self.BOLD}{self.GREEN}✓ Proceso completado exitosamente.{self.RESET}\n")
    
    def print_progress(self, message: str):
        """Imprime un mensaje de progreso en una nueva línea."""
        self._print(f"{self.CYAN}{self.DOT} {message}")
    
    def print_info(self, message: str):
        """Imprime un mensaje informativo."""
        self._print(f"{self.BLUE}» {message}")

    def print_success(self, message: str):
        """Imprime un mensaje de éxito."""
        self._print(f"{self.GREEN}{self.TICK} {message}")
        
    def print_warning(self, message: str):
        """Imprime un mensaje de advertencia."""
        self._print(f"{self.YELLOW}! {message}")

    def print_error(self, message: str):
        """Imprime un mensaje de error."""
        self._print(f"{self.RED}{self.CROSS} {message}")
    
    def print_on_line(self, message: str):
        """
        Imprime un mensaje que sobrescribe la línea actual.
        Útil para barras de progreso.
        """
        self._print(f"{self.CYAN}{message}", end='\r')
