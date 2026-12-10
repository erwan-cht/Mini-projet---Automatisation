namespace DataAccess.Tests;

public class ValidationTests
{
    [Theory]
    [InlineData("EAN13", "4006381333931", "saisie")]
    [InlineData("QRCODE", "https://www.u-picardie.fr", "image")]
    [InlineData("QRCODE", "x", "saisie")]
    [InlineData("QRCODE", "BEGIN:VCARD\nFN:Jean Dupont\nEND:VCARD", "image")] // espaces et retours à la ligne conservés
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

    [Theory]
    [InlineData("EAN13", "4006381333931", true)]
    [InlineData("EAN8", "96385074", false)]        // type non géré, même si zbar sait le lire
    [InlineData("EAN13", "4006 381333931", false)] // espaces : doivent être retirés par decode avant
    public void Mise_a_jour_valide_type_et_valeur(string type, string value, bool ok) =>
        Assert.Equal(ok, Validation.CheckCode(type, value) is null);

    [Fact]
    public void Emojis_comptes_comme_un_caractere_chacun()
    {
        var emoji = "\U0001F600"; // 😀 = 2 unités UTF-16 mais 1 caractère
        Assert.Null(Validation.CheckCode("QRCODE", string.Concat(Enumerable.Repeat(emoji, 2000))));
        Assert.NotNull(Validation.CheckCode("QRCODE", string.Concat(Enumerable.Repeat(emoji, 2001))));
    }

    [Fact]
    public void Caractere_nul_refuse() =>
        Assert.NotNull(Validation.CheckCode("QRCODE", "a\0b"));

    [Fact]
    public void Valeur_trop_longue_refusee() =>
        Assert.NotNull(Validation.Check(new ScanIn("QRCODE", new string('a', 2001), "image")));
}
