namespace DataAccess.Tests;

public class ValidationTests
{
    [Theory]
    [InlineData("EAN13", "4006381333931", "saisie")]
    [InlineData("QRCODE", "https://www.u-picardie.fr", "image")]
    [InlineData("QRCODE", "x", "saisie")]
    public void Entree_valide_acceptee(string type, string value, string source) =>
        Assert.Null(Validation.Check(new ScanIn(type, value, source)));

    [Theory]
    [InlineData(null, "4006381333931", "saisie")]   // type absent
    [InlineData("UPC", "4006381333931", "saisie")]  // type inconnu
    [InlineData("EAN13", "4006381333931", "web")]   // source inconnue
    [InlineData("EAN13", "400638133393", "saisie")] // 12 chiffres
    [InlineData("EAN13", "40063813339A1", "saisie")]// lettre
    [InlineData("EAN13", "４００６３８１３３３９３１", "saisie")] // chiffres non ASCII
    [InlineData("QRCODE", "", "image")]             // vide
    [InlineData("QRCODE", null, "image")]           // absent
    public void Entree_invalide_refusee(string? type, string? value, string? source) =>
        Assert.NotNull(Validation.Check(new ScanIn(type, value, source)));

    [Fact]
    public void Valeur_trop_longue_refusee() =>
        Assert.NotNull(Validation.Check(new ScanIn("QRCODE", new string('a', 2001), "image")));
}
