#!/usr/bin/env python3
"""Déployer D5 depuis le clone courant, avec suivi et reprise des étapes réussies."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import quote
import uuid

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / '.deploy/parcours-d5.json'
SPEC = importlib.util.spec_from_file_location('suivi', ROOT / 'infra/scripts/suivre-deploiement.py')
suivi = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(suivi)
REVIEW_SPEC = importlib.util.spec_from_file_location('review', ROOT / 'infra/scripts/check-review-gate.py')
review = importlib.util.module_from_spec(REVIEW_SPEC)
REVIEW_SPEC.loader.exec_module(review)
STEPS = ('prepare', 'certificate', 'https', 'cutover', 'dns', 'open', 'done')


def command(*args):
    return subprocess.run(args, cwd=ROOT, check=True, text=True, capture_output=True).stdout


def confirm(message, word='oui'):
    prompt = f'{message}\nEntrée pour continuer (ou {word}); non pour arrêter : '
    while True:
        answer = input(prompt).strip().casefold()
        if answer in ('', 'oui', 'o', word.casefold()):
            return
        if answer in ('non', 'n'):
            raise SystemExit('Arrêt demandé. Relancer la même commande sans options pour reprendre.')
        print('Réponse non reconnue : appuyer sur Entrée pour continuer, ou taper non pour arrêter.', flush=True)


def save(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE.with_suffix('.tmp')
    temporary.write_text(json.dumps(state, indent=2) + '\n')
    temporary.replace(STATE)


def load(repository):
    if not STATE.exists():
        return None
    state = json.loads(STATE.read_text())
    if (state.get('repository') != repository or state.get('step') not in STEPS
            or not re.fullmatch(r'[a-f0-9]{40}', state.get('sha', ''))
            or (state.get('run') is not None and (type(state['run']) is not int or state['run'] <= 0))):
        raise ValueError('Reprise locale invalide ou destinée à un autre dépôt; vérifier .deploy/parcours-d5.json.')
    return state


def variables(repository):
    rows = json.loads(command('gh', 'variable', 'list', '--repo', repository,
                              '--env', 'production', '--json', 'name,value'))
    return {row['name']: row['value'] for row in rows}


def set_variable(repository, name, value):
    command('gh', 'variable', 'set', name, '--repo', repository,
            '--env', 'production', '--body', value)


def check_remote_workflow(repository):
    remote = command('gh', 'workflow', 'view', 'deploy.yml', '--ref', 'main', '--yaml', '--repo', repository)
    local = (ROOT / '.github/workflows/deploy.yml').read_text()
    if remote.strip() != local.strip():
        raise ValueError('Le workflow local diffère de celui publié sur main. Revoir le diff, '
                         'committer et pousser les changements D5 avant de lancer le déploiement. '
                         'Aucune demande de pipeline envoyée.')


def prerequisites(repository, values):
    required = ('AWS_ROLE_ARN', 'TF_STATE_BUCKET', 'PUBLIC_DOMAIN', 'SSH_ALLOWED_CIDRS')
    missing = [name for name in required if not values.get(name)]
    if not (values.get('SSH_PUBLIC_KEY') or values.get('SSH_PUBLIC_KEYS')):
        missing.append('SSH_PUBLIC_KEYS ou SSH_PUBLIC_KEY')
    if missing:
        raise ValueError('Variables production manquantes : ' + ', '.join(missing))
    # Lecture des noms seulement : aucune valeur de secret n'est récupérable ici.
    secrets = json.loads(command('gh', 'secret', 'list', '--repo', repository,
                                 '--env', 'production', '--json', 'name'))
    if not {'SECRET_KEY', 'POSTGRES_PASSWORD'} <= {item['name'] for item in secrets}:
        raise ValueError('Conserver SECRET_KEY et POSTGRES_PASSWORD dans production.')
    if not values.get('RDS_ENGINE_VERSION'):
        version = input('Version mineure PostgreSQL 17 vérifiée disponible dans AWS : ').strip()
        if not re.fullmatch(r'17\.[0-9]+', version):
            raise ValueError('Version mineure 17 explicite requise; aucune version devinée.')
        set_variable(repository, 'RDS_ENGINE_VERSION', version)


def dispatch(state, mode, opening, applying):
    if state.get('dispatching'):
        raise ValueError('Demande précédente sans ID confirmé : consulter gh run list avant toute relance. '
                         'Reporter son ID dans le champ run et retirer dispatching du fichier de reprise.')
    state['dispatching'] = True
    state['run_kind'] = 'apply' if applying else 'plan'
    save(state)
    options = dict(mode=mode, apply=applying, confirm_open=opening)
    if applying:
        options.update(plan_run_id=state['plan_run'], approved_digest=state['approved_digest'])
    try:
        state['run'] = suivi.launch(state['sha'], **options)
    except subprocess.CalledProcessError as error:
        diagnostic = f'{error.stderr or ""}\n{error.stdout or ""}'
        if re.search(r'HTTP\s+422\b', diagnostic) and 'Unexpected inputs' in diagnostic:
            state.pop('dispatching')
            state.pop('run_kind')
            state['dispatch_rejected'] = 'unexpected_inputs'
            save(state)
            raise ValueError('GitHub a refusé le lancement : workflow distant incompatible. '
                             'Revoir et pousser les changements D5 sur main avant de relancer. '
                             'Aucun pipeline créé par cette demande.') from None
        raise
    state.pop('dispatching')
    save(state)


def watch_stage(state):
    run_id = state['run']
    print(f'Plan et approbation : https://github.com/{state["repository"]}/actions/runs/{run_id}', flush=True)
    if suivi.main([str(run_id)]):
        raise SystemExit('Pipeline en échec : parcours interrompu. Le même ID sera suivi à la reprise. '
                         'Consulter docs/deploiement.md avant toute nouvelle tentative de bascule.')


def approve_plan(state, mode, opening):
    with tempfile.TemporaryDirectory(prefix='cafe-plan-') as temporary:
        folder = Path(temporary)
        command('gh', 'run', 'download', str(state['plan_run']), '--repo', state['repository'],
                '--name', 'plan-d5', '--dir', temporary)
        approved_digest = review.digest(folder / 'review.json')
        wanted = dict(repository=state['repository'], sha=state['sha'], mode=mode,
                      confirm_open=str(opening).lower(), resume_release='')
        review.validate_bundle(folder, wanted, str(state['plan_run']), approved_digest)
        print('\n' + (folder / 'plan.txt').read_text() + '\n', flush=True)
        print(f'Plan {state["plan_run"]} — SHA {state["sha"]} — empreinte {approved_digest}', flush=True)
        confirm('Après lecture du plan ci-dessus, confirmer son application sur AWS ?', 'APPLIQUER')
        return approved_digest


def replan_preparation(state, ref=None):
    """Abandonner une approbation périmée, jamais l'état Terraform ni l'historique."""
    if (not state or state.get('kind') not in ('initial', 'fresh')
            or state.get('step') != 'prepare' or state.get('dispatching')
            or state.get('run_kind') != 'apply' or not state.get('run')):
        raise ValueError('Recalcul limité à une application de préparation en échec; '
                         'pour une bascule, suivre la récupération du guide.')
    repository = state['repository']
    run = json.loads(command('gh', 'api', f'repos/{repository}/actions/runs/{state["run"]}'))
    if (run.get('status') != 'completed' or run.get('conclusion') != 'failure'
            or run.get('event') != 'workflow_dispatch' or run.get('head_branch') != 'main'
            or run.get('path') != '.github/workflows/deploy.yml'
            or run.get('head_sha') != state['sha']):
        raise ValueError('Exécution distante non conforme ou encore active : aucun recalcul demandé.')
    check_remote_workflow(repository)
    sha = state['sha']
    if ref:
        sha = json.loads(command('gh', 'api', f'repos/{repository}/commits/{quote(ref, safe="")}'))['sha']
        if not re.fullmatch(r'[a-f0-9]{40}', sha):
            raise ValueError('SHA distant invalide.')
    confirm(f'Préparation {state["run"]} en échec : conserver les ressources et recalculer\n'
            f'un nouveau plan depuis l’état Terraform actuel, pour {sha} ?\n'
            'Corrections relues et publiées, blocages AWS résolus ? L’ancienne approbation sera abandonnée.',
            'RECALCULER')
    archive = STATE.with_name(f'parcours-d5-before-replan-{uuid.uuid4().hex}.json')
    with archive.open('x') as stream:
        stream.write(json.dumps(state, indent=2) + '\n')
    new_state = dict(repository=repository, sha=sha, kind=state['kind'], step='prepare',
                     previous_progress=archive.name)
    save(new_state)
    print(f'Progression précédente conservée : {archive}. Nouveau plan à revoir.', flush=True)
    return new_state


def retry_failed_plan(state, ref=None):
    """Nouvelle version seulement si le job de plan a échoué sans application."""
    if (not state or state.get('run_kind') != 'plan' or not state.get('run')
            or state.get('dispatching') or state.get('plan_run') or state.get('approved_digest')):
        raise ValueError('La reprise exige un plan en échec sans application ni approbation enregistrée.')
    repository = state['repository']
    endpoint = f'repos/{repository}/actions/runs/{state["run"]}'
    run = json.loads(command('gh', 'api', endpoint))
    if (run.get('status') != 'completed' or run.get('conclusion') != 'failure'
            or run.get('event') != 'workflow_dispatch' or run.get('head_branch') != 'main'
            or run.get('path') != '.github/workflows/deploy.yml'):
        raise ValueError('Exécution distante non conforme ou encore active; aucune reprise demandée.')
    jobs = json.loads(command('gh', 'api', endpoint + '/jobs?per_page=100'))
    rows = jobs.get('jobs', [])
    if (jobs.get('total_count') != len(rows)
            or len(rows) != 3
            or {job['name']: job.get('conclusion') for job in rows}
            != {'plan': 'failure', 'approved': 'skipped', 'apply': 'skipped'}):
        raise ValueError('Absence d’application non confirmée dans les jobs; suivre le guide de récupération.')
    check_remote_workflow(repository)
    sha = state['sha']
    if ref:
        sha = json.loads(command('gh', 'api', f'repos/{repository}/commits/{quote(ref, safe="")}'))['sha']
        if not re.fullmatch(r'[a-f0-9]{40}', sha):
            raise ValueError('SHA distant invalide.')
    confirm(f'Le plan {state["run"]} a échoué avant application. Corrections relues et publiées ?\n'
            f'Reprendre l’étape {state["step"]} avec un nouveau plan pour {sha} ?', 'REPRENDRE')
    archive = STATE.with_name(f'parcours-d5-before-retry-{uuid.uuid4().hex}.json')
    with archive.open('x') as stream:
        stream.write(json.dumps(state, indent=2) + '\n')
    new_state = dict(repository=repository, sha=sha, kind=state['kind'], step=state['step'],
                     previous_progress=archive.name)
    save(new_state)
    print(f'Progression précédente conservée : {archive}. Nouveau plan à revoir.', flush=True)
    return new_state


def run_stage(state, mode, *, opening=False):
    """Plan, revue explicite, puis application du même paquet, avec reprise par ID."""
    if state.get('dispatching'):
        raise ValueError('Demande précédente sans ID confirmé : consulter gh run list avant toute relance. '
                         'Reporter son ID dans run et retirer dispatching après vérification.')
    if state.get('run') and state.get('run_kind') not in ('plan', 'apply'):
        raise ValueError('Suivi ancien format : vérifier manuellement l’exécution enregistrée avant de reprendre.')
    if not state.get('plan_run'):
        if not state.get('run'):
            dispatch(state, mode, opening, False)
        watch_stage(state)
        state['plan_run'] = state.pop('run')
        state.pop('run_kind')
        save(state)
    if not state.get('run'):
        state['approved_digest'] = approve_plan(state, mode, opening)
        save(state)
        dispatch(state, mode, opening, True)
    watch_stage(state)
    for key in ('run', 'run_kind', 'plan_run', 'approved_digest'):
        state.pop(key, None)
    save(state)


def initial(state):
    fresh = state.get('kind') == 'fresh'
    preparation = 'fresh_prepare' if fresh else 'prepare'
    while state['step'] != 'done':
        step = state['step']
        if step == 'prepare':
            run_stage(state, preparation)
        elif step == 'certificate':
            print('Ajouter les CNAME de validation ACM du résumé précédent dans Cloudflare, DNS only.\n'
                  'Conserver le routage actuel du site. Attendre ACM : ISSUED.')
            confirm('Le certificat ACM est-il ISSUED ?', 'ISSUED')
            set_variable(state['repository'], 'ACM_READY', 'true')
        elif step == 'https':
            run_stage(state, preparation)
        elif step == 'cutover':
            if not state.get('run'):
                if fresh:
                    confirm('Initialiser la base RDS vide et démarrer les deux applications en maintenance ?',
                            'INITIALISER')
                else:
                    confirm('La bascule va arrêter D4 et transférer sa base vers RDS.\n'
                            'Maintenance annoncée, tâches externes arrêtées et plan de récupération relu ?',
                            'BASCULER')
            run_stage(state, 'fresh' if fresh else 'cutover')
        elif step == 'dns':
            print('Dans Cloudflare : faire pointer le CNAME du site vers le DNS ALB du résumé,\n'
                  'proxy activé, TLS Full (strict), cache exclu pour /healthz et les pages dynamiques.\n'
                  'Vérifier /healthz public : 200, X-Cafe-Release = ' + state['sha'] + ',\n'
                  'X-Cafe-Maintenance = 1, Cache-Control = no-store. Voir le guide D5.')
            confirm('DNS, TLS et contrôles publics vérifiés ?', 'DNS-VERIFIE')
        elif step == 'open':
            if not state.get('run'):
                confirm('Réouvrir les écritures sur RDS, avec les deux instances saines ?', 'OUVRIR')
            run_stage(state, 'rolling', opening=True)
        state['step'] = STEPS[STEPS.index(step) + 1]
        save(state)
    print('Parcours terminé. Recueillir les preuves B1–B10, la restauration et la vidéo selon le guide D5.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', help='Version distante (défaut : main); figée en SHA pour tout le parcours.')
    parser.add_argument('--repo', help='Dépôt explicite; sinon dépôt du clone sélectionné par GitHub CLI.')
    parser.add_argument('--mode', choices=('initial', 'fresh', 'rolling', 'recover'), help='initial : transfert D4; fresh : sans D4; rolling : mise à jour; recover : recréer les EC2 manquantes.')
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument('--replan-prepare', action='store_true',
                        help='Après application de préparation en échec : archiver le suivi et demander un nouveau plan.')
    recovery.add_argument('--retry-plan', action='store_true',
                          help='Après échec du plan sans application : reprendre l’étape, éventuellement avec --ref main.')
    args = parser.parse_args(argv)
    repository = args.repo or suivi.configured_repo()
    repo_command = ['gh', 'repo', 'view', '--json', 'nameWithOwner']
    if repository:
        repo_command.insert(3, repository)
    repository = json.loads(command(*repo_command))['nameWithOwner']
    os.environ['GH_REPO'] = repository
    print(f'Dépôt : {repository} ; configuration et secrets : production.', flush=True)
    state = load(repository)
    if args.retry_plan:
        if args.mode:
            raise ValueError('La reprise conserve le mode enregistré; ne pas fournir --mode.')
        state = retry_failed_plan(state, args.ref)
    if args.replan_prepare:
        if args.mode:
            raise ValueError('Le recalcul conserve le mode enregistré; ne pas fournir --mode.')
        state = replan_preparation(state, args.ref)
    # Une première demande explicitement rejetée n'a jamais démarré : résoudre
    # de nouveau main après sa publication, sans réutiliser l'ancien SHA D4.
    if (state and state.get('dispatch_rejected') == 'unexpected_inputs' and state['step'] == 'prepare'
            and not state.get('run') and not state.get('plan_run')):
        state = None
    if state and (state['step'] != 'done' or state.get('run') or state.get('dispatching') or state.get('plan_run')):
        if args.mode or (args.ref and not (args.replan_prepare or args.retry_plan)):
            raise ValueError('Parcours en cours : relancer sans --mode ni --ref pour suivre la même version.')
        if state.get('kind') in ('rolling', 'recover'):
            run_stage(state, state['kind'])
            save(state)
        else:
            initial(state)
        return 0
    check_remote_workflow(repository)
    mode = args.mode or ('rolling' if state else input('Transfert D4 (initial), installation sans D4 (fresh) ou mise à jour (rolling) : ').strip())
    if mode not in ('initial', 'fresh', 'rolling', 'recover'):
        raise ValueError('Choisir initial, fresh, rolling ou recover.')
    if mode == 'recover' and not re.fullmatch(r'[a-f0-9]{40}', args.ref or ''):
        raise ValueError('La récupération exige --ref avec le SHA de la version déjà déployée, sans mise à jour du schéma.')
    if mode in ('initial', 'fresh') and state:
        raise ValueError('Installation déjà terminée dans ce clone; utiliser rolling.')
    sha = json.loads(command('gh', 'api', f'repos/{repository}/commits/{quote(args.ref or "main", safe="")}'))['sha']
    if not re.fullmatch(r'[a-f0-9]{40}', sha):
        raise ValueError('SHA distant invalide.')
    prerequisites(repository, variables(repository))
    print(f'Version distante déployée : {sha}. Les modifications locales ne sont pas envoyées.', flush=True)
    confirm('Diff relu, code et workflow D5 poussés sur main, runner en ligne et permissions IAM D5\n'
            'du bootstrap validées puis appliquées selon le guide ?', 'DEPLOYER')
    state = dict(repository=repository, sha=sha, step='prepare' if mode in ('initial', 'fresh') else 'done', kind=mode)
    save(state)
    if mode in ('initial', 'fresh'):
        initial(state)
    else:
        run_stage(state, mode)
        save(state)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f'Déploiement interrompu : {error}. Consulter docs/deploiement.md.') from None
    except (KeyboardInterrupt, EOFError):
        raise SystemExit('Suivi interrompu. Relancer la même commande; le pipeline déjà lancé peut continuer.') from None
