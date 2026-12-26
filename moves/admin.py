from django.contrib import admin
from .models import Move,Task,Appointment
@admin.register(Move)
class MoveAdmin(admin.ModelAdmin):
    list_display=['title','owner','move_date','home_size','budget','currency']
    list_filter=['home_size','currency']
    search_fields=['title','owner__username']
admin.site.register(Task)
admin.site.register(Appointment)
