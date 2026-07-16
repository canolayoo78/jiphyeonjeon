package com.ssafy.api.controller;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.api.request.UserLoginPostReq;
import com.ssafy.api.response.UserLoginPostRes;
import com.ssafy.api.service.UserService;
import com.ssafy.common.model.response.BaseResponseBody;
import com.ssafy.common.util.JwtTokenUtil;
import com.ssafy.db.entity.User;

import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import io.swagger.annotations.ApiParam;
import io.swagger.annotations.ApiResponse;
import io.swagger.annotations.ApiResponses;

@Api(value = "Auth API", tags = {"Auth."})
@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {
    @Autowired
    UserService userService;

    @Autowired
    PasswordEncoder passwordEncoder;

    @PostMapping("/login")
    @ApiOperation(value = "Login", notes = "Authenticate with user id and password, then issue a JWT token.")
    @ApiResponses({
        @ApiResponse(code = 200, message = "Success", response = UserLoginPostRes.class),
        @ApiResponse(code = 401, message = "Invalid password", response = BaseResponseBody.class),
        @ApiResponse(code = 404, message = "User not found", response = BaseResponseBody.class),
        @ApiResponse(code = 500, message = "Server error", response = BaseResponseBody.class)
    })
    public ResponseEntity<UserLoginPostRes> login(
            @RequestBody @ApiParam(value = "Login request", required = true) UserLoginPostReq loginInfo) {
        String userId = loginInfo.getId();
        String password = loginInfo.getPassword();

        User user = userService.getUserByUserId(userId);
        if (user == null) {
            return ResponseEntity.status(404)
                    .body(UserLoginPostRes.of(404, "존재하지 않는 계정입니다.", null));
        }

        if (passwordEncoder.matches(password, user.getPassword())) {
            return ResponseEntity.ok(UserLoginPostRes.of(200, "Success", JwtTokenUtil.getToken(userId)));
        }

        return ResponseEntity.status(401)
                .body(UserLoginPostRes.of(401, "잘못된 비밀번호입니다.", null));
    }
}
