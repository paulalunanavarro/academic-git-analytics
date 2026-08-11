# TFG - Plataforma de analítica de actividad Git para trabajos académicos

Trabajo Fin de Grado orientado al análisis de actividad en repositorios GitHub
de proyectos académicos mediante Django, PostgreSQL, PySpark y Power BI.

## Estructura

- backend/: aplicación Django principal
- synthetic_generator/: generador de datos sintéticos
- pyspark/: procesos de transformación y análisis con PySpark
- powerbi/: recursos y reportes de Power BI
- docs/: documentación del proyecto

## Inicio rápido

1. Crear entorno virtual: `python -m venv .venv`
2. Activar entorno: `.venv\Scripts\activate`
3. Instalar dependencias: `pip install -r requirements.txt`
4. Ejecutar backend: `python backend/manage.py runserver`
