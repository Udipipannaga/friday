package tech.frieday.mobile;

public final class NavigationPolicyTest {
    public static void main(String[] args) {
        String[] ok = {"https://frieday.tech/", "https://frieday.tech:443/api/me",
            "HTTPS://FRIEDAY.TECH/chat"};
        String[] bad = {"http://frieday.tech/", "https://frieday.tech.evil.test/",
            "https://evil.test@frieday.tech/", "https://frieday.tech@evil.test/",
            "https://frieday.tech:444/", "javascript:alert(1)", "file:///etc/passwd",
            "content://frieday.tech/data", "https://frieday.tech\\@evil.test/", null};
        for (String url : ok) if (!NavigationPolicy.trusted(url)) throw new AssertionError(url);
        for (String url : bad) if (NavigationPolicy.trusted(url)) throw new AssertionError(url);
        if (!NavigationPolicy.externalHttps("https://example.org/")) throw new AssertionError("external");
        for (String url : new String[]{"http://example.org/","javascript:1","https://x@y.com",null})
            if (NavigationPolicy.externalHttps(url)) throw new AssertionError(url);
        System.out.println("Navigation policy: 18 checks passed");
    }
}
