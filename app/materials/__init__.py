from flask import Blueprint

materials = Blueprint('materials', __name__)

from app.materials import views
