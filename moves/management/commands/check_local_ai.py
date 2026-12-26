from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from moves.models import Move
from moves.planning import PlanningError, refine_locally, standard_plan


class Command(BaseCommand):
    help = 'Test local AI with fictional move details; does not create or change database records.'

    def handle(self, *args, **options):
        move = Move(title='Fictional demo', move_date=timezone.localdate()+timedelta(days=30),
                    timezone='UTC', origin='Demo A', destination='Demo B', home_size='2bed',
                    budget='25000', currency='INR', needs_movers=True, needs_cleaning=True,
                    needs_transport=False, access_notes='Third floor, no lift; fragile desk.')
        self.stdout.write(f'Testing local model {settings.OLLAMA_MODEL}; allow up to {settings.OLLAMA_TIMEOUT} seconds...')
        try:
            plan = refine_locally(move, standard_plan(move))
        except PlanningError as exc:
            raise CommandError(str(exc)) from exc
        tips = sum('Local AI suggestion:' in task.notes for task in plan.tasks)
        self.stdout.write(self.style.SUCCESS(f'Local AI passed: valid structured plan with {len(plan.tasks)} tasks and {tips} tailored instructions. No records were saved.'))
