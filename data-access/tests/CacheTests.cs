using StackExchange.Redis;

namespace DataAccess.Tests;

public class CacheTests
{
    // Redis volontairement injoignable (port 1) : le cache doit s'effacer sans jamais lever d'exception.
    static Cache CacheSansRedis()
    {
        var options = ConfigurationOptions.Parse("127.0.0.1:1");
        options.AbortOnConnectFail = false;
        options.ConnectTimeout = 100;
        options.AsyncTimeout = 200;
        options.SyncTimeout = 200;
        return new Cache(ConnectionMultiplexer.Connect(options).GetDatabase(), TimeSpan.FromSeconds(60));
    }

    [Fact]
    public async Task Redis_indisponible_lecture_renvoie_null()
    {
        var cache = CacheSansRedis();
        Assert.False(cache.IsUp);
        Assert.Null(await cache.Get<Scan>("scan:1"));
    }

    [Fact]
    public async Task Redis_indisponible_ecriture_et_suppression_ne_plantent_pas()
    {
        var cache = CacheSansRedis();
        await cache.Set("scan:1", new Scan(1, "EAN13", "4006381333931", "saisie", DateTimeOffset.UtcNow));
        await cache.Remove("scan:1", "scans:recent");
    }
}
