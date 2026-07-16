/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  io.swagger.annotations.Api
 *  io.swagger.annotations.ApiOperation
 *  org.springframework.beans.factory.annotation.Autowired
 *  org.springframework.http.ResponseEntity
 *  org.springframework.security.core.Authentication
 *  org.springframework.web.bind.annotation.GetMapping
 *  org.springframework.web.bind.annotation.RequestMapping
 *  org.springframework.web.bind.annotation.RestController
 *  springfox.documentation.annotations.ApiIgnore
 */
package com.ssafy.api.controller;

import com.ssafy.api.response.ConferenceHistoryRes;
import com.ssafy.api.service.HistoryService;
import com.ssafy.common.auth.SsafyUserDetails;
import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import java.util.List;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import springfox.documentation.annotations.ApiIgnore;

@Api(value="\uc774\ub825 API", tags={"History"})
@RestController
@RequestMapping(value={"/api/v1/histories"})
public class HistoryController {
    @Autowired
    private HistoryService historyService;

    @GetMapping
    @ApiOperation(value="\uc9c0\ub09c \ud68c\uc758 \uc774\ub825", notes="\ub85c\uadf8\uc778\ud55c \uc0ac\uc6a9\uc790\uc758 \uc9c0\ub09c \ud68c\uc758 \uc774\ub825\uc744 \uc870\ud68c\ud55c\ub2e4.")
    public ResponseEntity<List<ConferenceHistoryRes>> getHistoryList(@ApiIgnore Authentication authentication) {
        SsafyUserDetails userDetails = (SsafyUserDetails)authentication.getDetails();
        return ResponseEntity.ok(this.historyService.getHistoryList(userDetails.getUsername()));
    }
}

