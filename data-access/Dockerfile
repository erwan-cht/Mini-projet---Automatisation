# --- Étape build : SDK complet (≈ 800 Mo), jetée à la fin ---
FROM mcr.microsoft.com/dotnet/sdk:10.0-alpine AS build
WORKDIR /src
# On copie d'abord le .csproj seul : la couche "restore" reste en cache tant que les dépendances ne changent pas.
COPY src/DataAccess.csproj src/
RUN dotnet restore src/DataAccess.csproj
COPY src/ src/
RUN dotnet publish src/DataAccess.csproj -c Release --no-restore -o /app

# Tests, exécutés pendant la construction : sh run-tests.sh data-access
FROM build AS test
COPY tests/ tests/
RUN dotnet test tests/DataAccess.Tests.csproj -c Release

# --- Image finale : runtime ASP.NET seul + l'appli compilée ---
FROM mcr.microsoft.com/dotnet/aspnet:10.0-alpine
WORKDIR /app
COPY --from=build /app .
# Utilisateur non-root fourni par l'image Microsoft
USER $APP_UID
EXPOSE 8080
ENTRYPOINT ["dotnet", "DataAccess.dll"]
