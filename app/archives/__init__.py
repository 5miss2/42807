from flask import Blueprint

archives = Blueprint('archives', __name__)

from app.archives import views
