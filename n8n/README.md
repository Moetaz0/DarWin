# Automatisation n8n — finalisation DarWin

Le dossier `workflows/` contient le workflow n8n livré pour la phase de
finalisation de Release 3. Il illustre l'intégration entre n8n et l'API REST
Django sans remplacer le backend.

## Workflow fourni

`workflows/darwin-finalisation.json` :

1. est déclenché chaque jour ouvré à 18 h, ou manuellement pour un test ;
2. obtient un jeton JWT via `POST /api/auth/login/` avec un compte de service ;
3. appelle `GET /api/buildings/` avec l'en-tête `Authorization: Bearer <access>` ;
4. calcule le nombre d'annonces sans description IA ;
5. envoie un rapport par courriel à l'administrateur.

## Installation

1. Dans n8n, importer `workflows/darwin-finalisation.json`.
2. Configurer les variables d'environnement de l'instance n8n :

   ```text
   DARWIN_API_URL=http://localhost:8000/api
   DARWIN_SERVICE_EMAIL=service-account@example.com
   DARWIN_SERVICE_PASSWORD=<mot de passe du compte de service>
   DARWIN_ADMIN_EMAIL=admin@example.com
   DARWIN_FROM_EMAIL=n8n@example.com
   ```

3. Sélectionner une credential SMTP dans le nœud **Rapport admin**.
4. Activer le workflow.

Le compte de service doit être un utilisateur `landlord` actif. Le workflow
n'utilise que des endpoints REST existants ; aucune modification du backend
n'est nécessaire.
