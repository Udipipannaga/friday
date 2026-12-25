package tech.frieday.mobile;

import java.net.URI;

/** Intentionally strict: a FRIDAY session is never rendered in another origin. */
public final class NavigationPolicy {
    public static final String HOME = "https://frieday.tech/";
    private NavigationPolicy() {}

    public static boolean trusted(String value) {
        try {
            URI uri = new URI(value);
            return "https".equalsIgnoreCase(uri.getScheme())
                && "frieday.tech".equalsIgnoreCase(uri.getHost())
                && uri.getRawUserInfo() == null
                && (uri.getPort() == -1 || uri.getPort() == 443);
        } catch (Exception invalid) {
            return false;
        }
    }

    public static boolean externalHttps(String value) {
        try {
            URI uri = new URI(value);
            return "https".equalsIgnoreCase(uri.getScheme())
                && uri.getHost() != null && uri.getRawUserInfo() == null;
        } catch (Exception invalid) {
            return false;
        }
    }
}
