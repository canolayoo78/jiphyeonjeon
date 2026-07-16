/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.core.annotation.Order
 *  org.springframework.core.io.ClassPathResource
 *  org.springframework.http.MediaType
 *  org.springframework.http.ResponseEntity
 *  org.springframework.stereotype.Controller
 *  org.springframework.util.StreamUtils
 *  org.springframework.web.bind.annotation.GetMapping
 */
package com.ssafy.config;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import org.springframework.core.annotation.Order;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Controller;
import org.springframework.util.StreamUtils;
import org.springframework.web.bind.annotation.GetMapping;

@Controller
@Order(value=0x7FFFFFFF)
public class IndexController {
    private static final String INDEX_PATH = "/dist/index.html";

    @GetMapping(value={"/"})
    public ResponseEntity<String> serveIndex() throws IOException {
        ClassPathResource resource = new ClassPathResource(INDEX_PATH);
        if (!resource.exists()) {
            return ResponseEntity.notFound().build();
        }
        String body = StreamUtils.copyToString((InputStream)resource.getInputStream(), (Charset)StandardCharsets.UTF_8);
        return ResponseEntity.ok().contentType(MediaType.parseMediaType((String)"text/html;charset=UTF-8")).body(body);
    }
}

