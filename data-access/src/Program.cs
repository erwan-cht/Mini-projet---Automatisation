using System.Text.Json;
using Microsoft.AspNetCore.Diagnostics;
using Npgsql;
using StackExchange.Redis;

static string Env(string name) =>
    Environment.GetEnvironmentVariable(name) ?? throw new InvalidOperationException($"Variable d'environnement {name} manquante");

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();

var db = NpgsqlDataSource.Create(new NpgsqlConnectionStringBuilder
{
    Host = Env("DB_HOST"),
    Database = Env("POSTGRES_DB"),
    Username = Env("DA_DB_USER"),
    Password = Env("DA_DB_PASSWORD"),
}.ConnectionString);

// abortConnect=false : le service démarre même si Redis est absent (le cache n'est qu'une optimisation).
var redisOptions = ConfigurationOptions.Parse(Env("REDIS_HOST"));
redisOptions.Password = Env("REDIS_PASSWORD");
redisOptions.AbortOnConnectFail = false;
redisOptions.ConnectTimeout = 2000;
redisOptions.SyncTimeout = 1000;
var cache = new Cache(ConnectionMultiplexer.Connect(redisOptions).GetDatabase(),
                      TimeSpan.FromSeconds(int.Parse(Env("CACHE_TTL_SECONDS"))));

var app = builder.Build();

// Base injoignable => 503 lisible au lieu d'une erreur 500 brute.
app.UseExceptionHandler(e => e.Run(async ctx =>
{
    var ex = ctx.Features.Get<IExceptionHandlerFeature>()?.Error;
    var dbDown = ex is NpgsqlException;
    ctx.Response.StatusCode = dbDown ? 503 : 500;
    await ctx.Response.WriteAsJsonAsync(new { error = dbDown ? "Base de données indisponible" : "Erreur interne" });
}));
app.UseSwagger();
app.UseSwaggerUI();

const string RecentKey = "scans:recent";
const int MaxLimit = 100;

app.MapGet("/health", async () =>
{
    try
    {
        await using var cmd = db.CreateCommand("SELECT 1");
        await cmd.ExecuteScalarAsync();
        return Results.Ok(new { status = "ok", cache = cache.IsUp ? "ok" : "indisponible" });
    }
    catch (NpgsqlException)
    {
        return Results.Json(new { status = "ko", error = "Base de données indisponible" }, statusCode: 503);
    }
});

app.MapGet("/scans", async (HttpContext ctx, int? limit) =>
{
    var n = Math.Clamp(limit ?? 20, 1, MaxLimit);
    // On met en cache les 100 derniers une seule fois, puis on découpe : une seule clé à invalider.
    var recent = await cache.Get<List<Scan>>(RecentKey);
    ctx.Response.Headers["X-Cache"] = recent is null ? "MISS" : "HIT";
    if (recent is null)
    {
        recent = [];
        await using var cmd = db.CreateCommand(
            "SELECT id, code_type, code_value, source, created_at FROM scans ORDER BY created_at DESC, id DESC LIMIT $1");
        cmd.Parameters.AddWithValue(MaxLimit);
        await using var r = await cmd.ExecuteReaderAsync();
        while (await r.ReadAsync()) recent.Add(Read(r));
        await cache.Set(RecentKey, recent);
    }
    return Results.Ok(recent.Take(n));
});

app.MapGet("/scans/{id:int}", async (HttpContext ctx, int id) =>
{
    var scan = await cache.Get<Scan>($"scan:{id}");
    ctx.Response.Headers["X-Cache"] = scan is null ? "MISS" : "HIT";
    if (scan is null)
    {
        await using var cmd = db.CreateCommand(
            "SELECT id, code_type, code_value, source, created_at FROM scans WHERE id = $1");
        cmd.Parameters.AddWithValue(id);
        await using var r = await cmd.ExecuteReaderAsync();
        if (!await r.ReadAsync()) return Results.NotFound(new { error = $"Scan {id} introuvable" });
        scan = Read(r);
        await cache.Set($"scan:{id}", scan);
    }
    return Results.Ok(scan);
});

app.MapPost("/scans", async (ScanIn input) =>
{
    var error = Validation.Check(input);
    if (error is not null) return Results.BadRequest(new { error });

    await using var cmd = db.CreateCommand(
        "INSERT INTO scans (code_type, code_value, source) VALUES ($1, $2, $3) RETURNING id, code_type, code_value, source, created_at");
    cmd.Parameters.AddWithValue(input.Type!);
    cmd.Parameters.AddWithValue(input.Value!);
    cmd.Parameters.AddWithValue(input.Source!);
    await using var r = await cmd.ExecuteReaderAsync();
    await r.ReadAsync();
    var scan = Read(r);

    await cache.Remove(RecentKey);
    return Results.Created($"/scans/{scan.Id}", scan);
});

app.MapDelete("/scans/{id:int}", async (int id) =>
{
    await using var cmd = db.CreateCommand("DELETE FROM scans WHERE id = $1");
    cmd.Parameters.AddWithValue(id);
    if (await cmd.ExecuteNonQueryAsync() == 0) return Results.NotFound(new { error = $"Scan {id} introuvable" });

    await cache.Remove($"scan:{id}", RecentKey);
    return Results.NoContent();
});

app.Run();

static Scan Read(NpgsqlDataReader r) =>
    new(r.GetInt32(0), r.GetString(1), r.GetString(2), r.GetString(3), r.GetFieldValue<DateTimeOffset>(4));

public record Scan(int Id, string Type, string Value, string Source, DateTimeOffset CreatedAt);

public record ScanIn(string? Type, string? Value, string? Source);

public static class Validation
{
    static readonly string[] Types = ["EAN13", "QRCODE"];
    static readonly string[] Sources = ["image", "saisie"];

    /// <summary>Retourne un message d'erreur, ou null si l'entrée est valide.</summary>
    public static string? Check(ScanIn input)
    {
        if (!Types.Contains(input.Type)) return "type doit valoir EAN13 ou QRCODE";
        if (!Sources.Contains(input.Source)) return "source doit valoir image ou saisie";
        if (string.IsNullOrEmpty(input.Value) || input.Value.Length > 2000) return "value doit contenir entre 1 et 2000 caractères";
        if (input.Type == "EAN13" && (input.Value.Length != 13 || !input.Value.All(char.IsAsciiDigit)))
            return "un EAN13 doit contenir exactement 13 chiffres";
        return null;
    }
}

/// <summary>Cache Redis "best effort" : toute panne Redis est ignorée et on retombe sur la base.</summary>
public class Cache(IDatabase redis, TimeSpan ttl)
{
    static readonly JsonSerializerOptions Json = JsonSerializerOptions.Web;

    public bool IsUp => redis.Multiplexer.IsConnected;

    public async Task<T?> Get<T>(string key) where T : class
    {
        try
        {
            var v = await redis.StringGetAsync(key);
            return v.IsNull ? null : JsonSerializer.Deserialize<T>(v.ToString(), Json);
        }
        catch (Exception e) when (e is RedisException or TimeoutException) { return null; }
    }

    public async Task Set<T>(string key, T value)
    {
        try { await redis.StringSetAsync(key, JsonSerializer.Serialize(value, Json), ttl); }
        catch (Exception e) when (e is RedisException or TimeoutException) { }
    }

    public async Task Remove(params string[] keys)
    {
        try { await redis.KeyDeleteAsync([.. keys.Select(k => (RedisKey)k)]); }
        catch (Exception e) when (e is RedisException or TimeoutException) { }
    }
}
