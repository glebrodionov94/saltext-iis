# iis_config

Use `configured` for one attribute or `batch_configured` for a section → attribute → typed value mapping. `get_many` instead takes section → list of attribute names.

```yaml
browse-policy:
  iis_config.batch_configured:
    - location: Default Web Site
    - settings:
        system.webServer/directoryBrowse: {enabled: false}
        system.webServer/httpProtocol: {allowKeepAlive: true}
        system.webServer/security/requestFiltering:
          requestLimits.maxAllowedContentLength: 30000000
          requestLimits.maxUrl: 4096
          requestLimits.maxQueryString: 2048
```

For config, collection and delegation, omit `location` for ApplicationHost.config root, or supply an existing site or site/application, without leading/trailing slash. Spaces, dots, word characters and hyphens are supported, with no leading/trailing space or dot. Location means **AppHost location**, not the site's physical web.config. Child web.config settings may differ. Effective matches including inherited values are left alone; a changed value writes at the selected scope and may affect children. Never use overlapping owners for one field. Preview reports drift, not write permission. Back up first; commits are not rolled back on verification failure. IIS itself may recycle affected applications.

Compared to WebConfigProperty and win_iis.webconfiguration_settings, section and attribute replace Filter/PropertyName. The three request limits above are byte counts (integer 0–4294967295, not quoted numbers or booleans). A zero limit is not a request to clear the setting. Use the exact dotted attribute name under the requestFiltering section; the child is not a delegation section. All other fields in `utils/d_config.py` `FIELDS` require native booleans: directory browsing, default document, compression, request filtering, authentication, HTTP protocol and errors. No arbitrary paths, XPath, provider expressions, collection indexes, credentials, strings or Absent/clear operation. Never pass secrets in Salt arguments. One validated batch uses one commit followed by a fresh read of all requested fields.
