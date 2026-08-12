from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """
    Usuario personalizado de la plataforma.

    Se parte del usuario estándar de Django para permitir
    futuras extensiones sin modificar el sistema de autenticación.
    """

    pass


