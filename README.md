# Hotel Voice Agent — Assistant vocal de réception hôtelière

> Assistant conversationnel vocal permettant aux clients de consulter leur profil et leurs réservations après vérification d’identité, ainsi que demander certaines modifications autorisées sur une réservation existante.

| Information | Détail |
|---|---|
| Auteur | Hamlili Farah |
| Cours | Technologies d'intelligence artificielle |
| Établissement | ENSA : École Nationale des Sciences Appliquées - Fès |
| Date | 8 Décembre 2026 |
| Dépôt | https://github.com/Farahcrafts/Hotel-Voice-Agent |

## Présentation

Hotel Voice Agent est une application web qui simule un assistant vocal de réception d’hôtel.

Le client parle dans son microphone. L’application transmet l’audio au modèle Gemini Live, affiche les transcriptions dans l’interface et restitue les réponses sous forme audio.

Lorsqu’une demande concerne un compte client, l’assistant utilise des outils Python pour :

- demander le nom complet du client;
- vérifier son identité;
- consulter ses réservations;
- modifier certaines informations autorisées;
- afficher les résultats dans l’interface.

Le projet est un prototype académique. Il ne peut pas créer une nouvelle réservation.

## Fonctionnalités

- Conversation vocale en temps réel.
- Capture du microphone dans le navigateur.
- Envoi de l’audio au modèle Gemini Live avec WebSocket.
- Transcription des paroles du client.
- Transcription et lecture audio des réponses de l’assistant.
- Affichage en direct des appels d’outils.
- Saisie sécurisée du nom complet dans un champ texte.
- Vérification du profil par nom et date de naissance.
- Consultation du prochain séjour.
- Consultation facultative des séjours passés.
- Modification du type de chambre.
- Ajout d’une demande spéciale.
- Refus automatique des modifications interdites.

## Parcours utilisateur

1. L’utilisateur ouvre l’application.
2. Il clique sur **Start conversation**.
3. Il autorise l’accès au microphone.
4. L’assistant souhaite la bienvenue.
5. Si l’utilisateur demande une information nécessitant son compte :
   - il saisit son nom complet dans le champ prévu;
   - il communique sa date de naissance;
   - l’application vérifie les informations dans DynamoDB.
6. Après vérification, l’assistant peut consulter les réservations.
7. Pour une modification, l’assistant demande confirmation.
8. L’application appelle l’outil de modification.
9. Le résultat est affiché et annoncé vocalement.

```mermaid
flowchart TD
    A[Ouvrir l'application] --> B[Démarrer la conversation]
    B --> C[Dialogue vocal avec Gemini]
    C --> D{Accès au compte nécessaire ?}
    D -- Non --> C
    D -- Oui --> E[Collecte du nom]
    E --> F[Collecte de la date de naissance]
    F --> G{Vérification réussie ?}
    G -- Non --> H[Refuser l'accès aux données]
    G -- Oui --> I{Action demandée}
    I -- Consultation --> J[Lire les réservations]
    I -- Modification --> K[Confirmer la modification]
    K --> L[Modifier DynamoDB]
    J --> M[Présenter le résultat]
    L --> M
